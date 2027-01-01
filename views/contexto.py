"""Conexión con la base y utilidades compartidas por las pantallas (solo interfaz)."""
from __future__ import annotations

import base64
import logging
import secrets
import threading
from dataclasses import dataclass

import streamlit as st

from core import auth, demo, logo, maestra, paleta, sava, schema, sesion, tenants
from core import config as cfg_mod
from core.inventario import pedido_sugerido, stock_por_sku, tabla_inventario
from core.money import format_cop
from core.particionado import Archivos, ArchivosGitHub, ArchivosMemoria, BackendParticionado
from core.storage import BaseNoDisponibleError, ConflictoError, GitHubBackend, MemoryBackend, Store
from core.timeutil import hora_colombiana, local_date, now_utc, parse_iso_utc
from views import ficha_navegador
from views.avisos import avisar, mostrar, vigilar_conexion

_registro_acceso = logging.getLogger("sava.acceso")
_APP = "sava-stock"  # separa las fichas de sesión de esta app de las de otras apps de SAVA


@dataclass
class Ctx:
    store: Store
    cfg: dict[str, str]
    en_la_nube: bool
    demo_publica: bool = False
    perfil: str = demo.PERFIL_ESTANCO
    negocio: tenants.Negocio | None = None  # None = el negocio principal de la app (sin `?n=`)

    @property
    def paleta(self) -> paleta.Paleta:
        """Colores del negocio (los de SAVA si no tiene marca propia)."""
        return self.negocio.paleta if self.negocio else tenants.paleta_de_perfil(self.perfil)

    @property
    def es_demo(self) -> bool:
        return self.cfg.get("demo.activo") == "si"


def _secreto(nombre: str, defecto: str = "") -> str:
    try:
        return str(st.secrets.get(nombre, defecto) or defecto)
    except (FileNotFoundError, KeyError, st.errors.StreamlitSecretNotFoundError):
        return defecto


def secreto(nombre: str, defecto: str = "") -> str:
    return _secreto(nombre, defecto)


def es_demo_publica() -> bool:
    """`DEMO_PUBLICA = "si"` en los secrets: demo de SAVA para posibles clientes (Ajustes bloqueados, se renueva
    cada día). La clave NUNCA se muestra en pantalla: la escribe quien hace la demostración."""
    return _secreto("DEMO_PUBLICA").strip().lower() in ("si", "sí", "true", "1")


def perfil_negocio() -> str:
    """Tipo del negocio principal (sin `?n=`): la demo de Stock es un estanco ficticio."""
    return demo.PERFIL_ESTANCO


def hay_nube() -> bool:
    return bool(_secreto("GITHUB_TOKEN") and _secreto("GITHUB_REPO"))


def _backend_de(repo: str, rama: str, ruta: str):
    """Backend de bytes: GitHub si hay nube, memoria si no (la misma pieza guarda libros y registro)."""
    if repo:
        return GitHubBackend(repo, _secreto("GITHUB_TOKEN"), path=ruta, branch=rama)
    return MemoryBackend()


def intervalo_guardado() -> float:
    """Segundos mínimos entre guardados a la nube (`GUARDADO_INTERVALO_S`, 30 por defecto = máx. 120 por hora)."""
    try:
        return max(0.0, float(_secreto("GUARDADO_INTERVALO_S", "30")))
    except ValueError:
        return 30.0


@st.cache_resource(show_spinner="Abriendo la base de datos…")
def _store(repo: str, rama: str, ruta: str, perfil: str, particionado: bool = False) -> Store:
    if repo:
        if particionado:  # negocio de `?n=`: catálogo + un archivo por mes; `ruta` es su carpeta
            backend = BackendParticionado(
                ArchivosGitHub(repo, _secreto("GITHUB_TOKEN"), rama), ruta, legado=f"{ruta}.xlsx"
            )
        else:
            backend = _backend_de(repo, rama, ruta)
        # Las ventas se confirman al instante y la nube se actualiza en segundo plano, con tope por hora.
        s = Store(backend, guardar_en_segundo_plano=True, intervalo_minimo=intervalo_guardado())
        s.cargar()
        return s
    # Sin secrets: modo demo en memoria (nada se guarda al reiniciar).
    s = Store(MemoryBackend())
    if perfil in demo.PERFILES and particionado:
        cfg_mod.guardar(s, demo.PERFILES[perfil])
    demo.cargar_demo(s)
    return s


@st.cache_resource(show_spinner=False)
def _directorio(repo: str, rama: str) -> tenants.Directorio:
    return tenants.Directorio(_backend_de(repo, rama, tenants.RUTA_REGISTRO))


def directorio() -> tenants.Directorio:
    nube = hay_nube()
    return _directorio(_secreto("GITHUB_REPO") if nube else "", _secreto("GITHUB_BRANCH", "main"))


@st.cache_resource(show_spinner=False)
def _archivos(repo: str, rama: str) -> Archivos:
    return ArchivosGitHub(repo, _secreto("GITHUB_TOKEN"), rama) if repo else ArchivosMemoria()


def _archivos_de_datos() -> Archivos:
    return _archivos(_secreto("GITHUB_REPO") if hay_nube() else "", _secreto("GITHUB_BRANCH", "main"))


@st.cache_resource(show_spinner=False, max_entries=32)
def _logo_uri(repo: str, ruta: str, version: str) -> str:
    data, _ = _archivos_de_datos().leer(ruta)
    return f"data:image/png;base64,{base64.b64encode(data).decode('ascii')}" if data else ""


def logo_de(negocio: tenants.Negocio | None) -> str:
    """Logo del negocio como data URI (vacío si no tiene). Un logo que no carga nunca impide entrar."""
    if negocio is None or not negocio.logo:
        return ""
    try:
        return _logo_uri(_secreto("GITHUB_REPO"), negocio.ruta_logo, negocio.logo)
    except (BaseNoDisponibleError, ConflictoError):
        return ""


def guardar_logo(slug: str, data: bytes) -> tenants.Negocio:
    """Guarda el logo en la carpeta privada del negocio y lo anota en el registro."""
    png = logo.preparar(data)
    archivos, ruta = _archivos_de_datos(), tenants.Negocio(slug, slug).ruta_logo
    _, sha = archivos.leer(ruta)
    archivos.escribir(ruta, png, sha, f"Logo de {slug}")
    return directorio().personalizar(slug, logo=logo.version(png))


def navegador() -> str:
    """Identificador al azar de esta pestaña (solo para contar intentos de clave)."""
    return st.session_state.setdefault("_navegador", secrets.token_hex(8))


# ------------------------------------------------------------------ sesión
# La sesión dura `auth.SESION_HORAS` (12) desde que se ingresa la clave y sobrevive a recargar la página: queda una
# ficha firmada en una cookie del navegador (`core/sesion.py`), una por negocio. Nunca va en la dirección (`?n=`).
def _ahora() -> int:
    return int(now_utc().timestamp())


@st.cache_resource(show_spinner=False)
def _anuladas() -> sesion.Anuladas:
    """Fichas cerradas con «Salir» (vale para todas las pestañas mientras el servidor esté encendido)."""
    return sesion.Anuladas()


@st.cache_resource(show_spinner=False)
def _secreto_al_azar() -> bytes:
    return secrets.token_bytes(32)


def _secreto_firma() -> bytes:
    """Firma de las fichas: sale de los secrets del servidor (no de las claves). Sin secrets (demo), uno al azar."""
    partes = (_secreto("SESION_SECRETO"), _secreto("GITHUB_TOKEN"))
    return sesion.secreto_desde(_APP, *partes) if any(partes) else _secreto_al_azar()


def _cookie_oculta(html: str) -> None:
    """Script de la cookie en un contenedor invisible (no ocupa espacio en la pantalla)."""
    with st.container(key="sava_cookie"):
        st.html(html, unsafe_allow_javascript=True)


def _token_del_navegador(slug: str) -> str | None:
    return ficha_navegador.leer(sesion.nombre_cookie(slug))


_LLAVES_SESION = ("autenticado", "master_ok", "ver_admin", "_ficha", "_inicio", "_uso", "_cookie_pendiente", "_soporte")


def _cerrar(slug: str, aviso: str = "") -> None:
    """Saca de la sesión: anula la ficha en el servidor y deja pendiente borrar la cookie del navegador."""
    ficha = st.session_state.get("_ficha")
    if ficha is not None:
        _anuladas().anular(ficha)
    for k in _LLAVES_SESION:
        st.session_state.pop(k, None)
    st.session_state["_borrar_cookie"] = sesion.nombre_cookie(slug)
    if aviso:
        st.session_state["_aviso_login"] = aviso


def abrir_sesion(slug: str, configurada: str, soporte: bool = False) -> None:
    """`soporte`: entró SAVA con la clave maestra. No se recuerda en el navegador y dura 30 minutos sin uso."""
    ahora, clave = _ahora(), sesion.clave_negocio(slug)
    ficha = sesion.nueva(clave, configurada, _secreto_firma(), ahora)
    st.session_state.pop("_borrar_cookie", None)
    st.session_state.update({"autenticado": clave, "_ficha": ficha, "_inicio": ahora, "_uso": ahora,
                             "_cookie_pendiente": None if soporte else sesion.firmar(ficha, _secreto_firma()),
                             "_soporte": maestra.marca(_secreto("MASTER_PASSWORD")) if soporte else ""})


def _restaurar(slug: str, configurada: str, ahora: int) -> bool:
    """Al recargar la página: retoma la sesión con la ficha del navegador, si sigue siendo válida."""
    token = _token_del_navegador(slug)
    if not token or st.session_state.get("_borrar_cookie") == sesion.nombre_cookie(slug):
        return False  # sin ficha, o recién cerró con «Salir» en esta pestaña
    ficha, vencida = sesion.validar(token, _secreto_firma(), _anuladas(), sesion.clave_negocio(slug), configurada,
                                    ahora)
    if vencida:
        _cerrar(slug, f"La sesión cumplió {auth.SESION_HORAS} horas. Ingrese la clave de nuevo.")
    if ficha is None:
        return False
    st.session_state.update({"autenticado": ficha.negocio, "_ficha": ficha, "_inicio": ficha.inicio, "_uso": ahora})
    return True


def sesion_abierta(slug: str, configurada: str) -> bool:
    """¿Sigue adentro? No, si es otro negocio, si cambiaron la clave, si tocó «Salir» o si pasaron las horas."""
    clave, ahora = sesion.clave_negocio(slug), _ahora()
    if st.session_state.get("autenticado") != clave and not _restaurar(slug, configurada, ahora):
        return False
    ficha = st.session_state.get("_ficha")
    if ficha is None or not sesion.sigue_valida(ficha, _secreto_firma(), _anuladas(), clave, configurada, ahora):
        _cerrar(slug)
        return False
    if sesion.estado(st.session_state.get("_inicio", 0), st.session_state.get("_uso", 0), ahora) == sesion.CERRADA:
        _cerrar(slug, f"La sesión se cerró por tiempo ({auth.SESION_HORAS} horas). Ingrese la clave de nuevo.")
        return False
    soporte = st.session_state.get("_soporte")
    if soporte and not maestra.sesion_sirve(soporte, _secreto("MASTER_PASSWORD"), st.session_state["_uso"], ahora):
        _cerrar(slug, "La sesión se cerró por seguridad. Ingrese la clave de nuevo.")
        return False
    st.session_state["_uso"] = ahora
    pendiente = st.session_state.pop("_cookie_pendiente", None)
    if pendiente:
        _cookie_oculta(sesion.script_guardar(sesion.nombre_cookie(slug), pendiente,
                                             sesion.segundos_restantes(ficha, ahora)))
    return True


def portada_sesion(slug: str) -> None:
    """En la pantalla de la clave: retoma la sesión guardada en el navegador, borra la cookie de una sesión cerrada y dice por qué se cerró."""
    nombre = st.session_state.pop("_borrar_cookie", None)
    if nombre:
        _cookie_oculta(sesion.script_borrar(nombre))
    else:
        ficha_navegador.pedir(sesion.nombre_cookie(slug))
    aviso = st.session_state.pop("_aviso_login", "")
    if aviso:
        st.warning(aviso, icon=":material/schedule:")


def aviso_fin_de_sesion(ctx: Ctx) -> None:
    """Cumplidas las horas, quien está trabajando tiene media hora para terminar antes de volver a entrar."""
    if sesion.estado(st.session_state.get("_inicio", 0), st.session_state.get("_uso", 0), _ahora()) != sesion.AVISO:
        return
    st.warning(f"Ya pasaron {auth.SESION_HORAS} horas desde que entró. Termine lo que está haciendo e ingrese la "
               "clave de nuevo.", icon=":material/schedule:")
    if st.button("Ingresar la clave de nuevo", icon=":material/login:", key="sesion_horas"):
        salir(ctx)


def slug_solicitado() -> str:
    """Valor de `?n=` en la dirección (vacío = el negocio principal de la app)."""
    pedido = str(st.query_params.get("n", "")).strip().lower()
    if pedido:  # Streamlit borra los parámetros al cambiar de página: el negocio se recuerda en la sesión
        st.session_state["_negocio_slug"] = pedido
    return st.session_state.get("_negocio_slug", "")


def store_de(negocio: tenants.Negocio | None) -> Store:
    """Base de un negocio: carpeta `negocios/<slug>/`, o el archivo principal de la app si no hay `?n=`."""
    nube = hay_nube()
    ruta = negocio.carpeta if negocio else _secreto("GITHUB_DB_PATH", "SAVA_STOCK_DB.xlsx")
    perfil = negocio.perfil if negocio else perfil_negocio()
    return _store(
        _secreto("GITHUB_REPO") if nube else "", _secreto("GITHUB_BRANCH", "main"), ruta, perfil, negocio is not None
    )


def clave_configurada(negocio: tenants.Negocio | None) -> str:
    """Clave (o hash) con la que se entra: la propia del negocio o la compartida APP_PASSWORD."""
    if negocio and negocio.clave_hash:
        return negocio.clave_hash
    clave = _secreto("APP_PASSWORD")
    return clave or ("" if hay_nube() else "demo")


def clave_correcta(ingresada: str, configurada: str) -> bool:
    if configurada.startswith("pbkdf2$"):
        return tenants.verificar(ingresada, configurada)
    return auth.clave_valida(ingresada, configurada)


@st.cache_resource(show_spinner=False)
def freno_maestra() -> maestra.Freno:
    """Uno solo para todos los negocios y para `?admin=1`: cambiar de enlace no da intentos nuevos."""
    return maestra.Freno()


def abre_maestra(ingresada: str) -> bool:
    """¿Es la clave maestra de SAVA? Sirve en cualquier negocio, salvo un rato tras demasiados fallos en el servidor."""
    return freno_maestra().abierto() and maestra.coincide(ingresada, _secreto("MASTER_PASSWORD"))


def anotar_soporte(store: Store, lugar: str) -> None:
    """Deja rastro del ingreso de SAVA en la base del negocio. Si no se puede guardar, igual entra."""
    _registro_acceso.warning("Ingreso de soporte SAVA · %s", lugar)
    try:
        cfg_mod.anotar_soporte(store, now_utc().isoformat(timespec="seconds"))
    except Exception:  # noqa: BLE001 - el rastro nunca impide entrar
        _registro_acceso.exception("No se pudo anotar el ingreso de soporte")


def obtener_ctx(negocio: tenants.Negocio | None = None) -> Ctx:
    publica = negocio.es_demo if negocio else es_demo_publica()
    perfil = negocio.perfil if negocio else perfil_negocio()
    store = store_de(negocio)
    cfg = cfg_mod.leer(store)
    if publica:
        cfg = _mantener_demo(store, cfg)
    return Ctx(store=store, cfg=cfg, en_la_nube=hay_nube(), demo_publica=publica, perfil=perfil, negocio=negocio)


_LOCK_DEMO = threading.Lock()


def _mantener_demo(store: Store, cfg: dict[str, str]) -> dict[str, str]:
    """Demo pública: si la base está vacía o la demo es de otro día, se regenera (una sola vez)."""
    hoy = local_date(now_utc())
    if not (store.tabla(schema.PRODUCTOS).empty or demo.necesita_renovar(cfg, hoy)):
        return cfg
    with _LOCK_DEMO:
        cfg = cfg_mod.leer(store)
        if store.tabla(schema.PRODUCTOS).empty or demo.necesita_renovar(cfg, hoy):
            try:
                with st.spinner("Preparando la demostración de hoy…"):
                    demo.cargar_demo(store, forzar_negocio=True)
            except (ConflictoError, BaseNoDisponibleError):
                return cfg
        return cfg_mod.leer(store)


def recargar_base(ctx: Ctx) -> None:
    ctx.store.cargar()


def ejecutar(accion, exito: str | None = None, guarda: bool = True):
    """Corre una operación de `core/` y muestra errores amables. Devuelve el resultado o None.

    Si la operación guarda algo (`guarda=True`), al terminar sale el aviso «Cambio guardado» con `exito` como detalle.
    """
    try:
        with st.spinner("Guardando…"):
            r = accion()
    except ConflictoError:
        st.error("Otra persona guardó un cambio al mismo tiempo. Ya actualicé los datos: repita la operación.")
        return None
    except BaseNoDisponibleError as exc:
        st.error(f"No se pudo guardar en la nube. Revise la conexión a internet. Detalle: {exc}")
        st.link_button("Avisar a SAVA por WhatsApp", sava.enlace_soporte(detalle=f"Error al guardar: {exc}"),
                       icon=":material/support_agent:")
        return None
    except ValueError as exc:
        st.error(str(exc))
        return None
    if guarda:
        avisar(exito)  # siempre: «Cambio guardado» (y el detalle si lo hay), para saber que todo quedó bien
    return r


def cop(v: int) -> str:
    return format_cop(int(v))


def productos_activos(ctx: Ctx):
    return ctx.store.memo("activos", lambda: ctx.store.tabla(schema.PRODUCTOS).query("activo == 1"))


def stock(ctx: Ctx) -> dict[str, int]:
    return ctx.store.memo("stock", lambda: stock_por_sku(ctx.store.tabla(schema.MOVIMIENTOS)))


def inventario(ctx: Ctx):
    return ctx.store.memo(
        "inventario",
        lambda: tabla_inventario(ctx.store.tabla(schema.PRODUCTOS), ctx.store.tabla(schema.MOVIMIENTOS)),
    )


def pedido(ctx: Ctx):
    hoy = local_date(now_utc()).isoformat()
    return ctx.store.memo(
        f"pedido_{hoy}",
        lambda: pedido_sugerido(ctx.store.tabla(schema.PRODUCTOS), ctx.store.tabla(schema.MOVIMIENTOS)),
    )


def estado_guardado(ctx: Ctx) -> None:
    """Indicador en la barra lateral: guardado, guardando o con problema."""
    if ctx.en_la_nube:
        _indicador(ctx.store)


@st.fragment(run_every=4)
def _indicador(store: Store) -> None:
    e = store.estado_sync()
    vigilar_conexion(e.pendiente, e.error, e.en_conflicto)
    mostrar()  # red de seguridad: un aviso que quedó en cola sale a más tardar en 4 segundos
    if e.en_conflicto:
        st.error("La base cambió fuera del programa. Vaya a Ajustes.", icon=":material/sync_problem:")
    elif e.error:
        st.warning("Sin conexión: los cambios se guardan cuando vuelva internet.", icon=":material/cloud_off:")
    elif e.pendiente:
        st.caption(":material/cloud_upload: Guardando en la nube…")
    else:
        hora = ""
        if e.ultimo_guardado_utc:
            hora = " · " + hora_colombiana(parse_iso_utc(e.ultimo_guardado_utc)).split(" ", 1)[1]
        st.caption(f":material/cloud_done: Todo guardado en la nube{hora}")


def salir(ctx: Ctx) -> None:
    """Cierra la sesión sin perder nada: si hay cambios en camino a la nube, espera a que lleguen."""
    if ctx.en_la_nube and ctx.store.estado_sync().pendiente:
        with st.spinner("Terminando de guardar en la nube antes de salir…"):
            listo = ctx.store.esperar_guardado(timeout=20)
        if not listo and not st.session_state.get("salir_sin_esperar"):
            st.session_state["salir_sin_esperar"] = True
            st.warning("Todavía hay cambios subiendo a la nube. Espere un momento y toque «Salir» otra vez. "
                       "Los cambios no se pierden: el programa los sigue subiendo solo.", icon=":material/cloud_upload:")
            return
    slug = st.session_state.get("_negocio_slug", "")
    ficha = st.session_state.get("_ficha")
    if ficha is not None:
        _anuladas().anular(ficha)  # la ficha deja de servir en el servidor, aunque el navegador aún la tenga
    st.session_state.clear()
    if slug:
        st.session_state["_negocio_slug"] = slug  # volver a la pantalla de acceso del mismo negocio
    st.session_state["_borrar_cookie"] = sesion.nombre_cookie(slug)
    st.rerun()
