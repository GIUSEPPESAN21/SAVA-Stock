"""Negocios: crea y administra los negocios que comparten esta app (solo para SAVA, con clave maestra)."""
from __future__ import annotations

from html import escape
from urllib.parse import urlsplit

import streamlit as st

from core import auth, config, demo, paleta, tenants
from core.logo import preparar
from core.timeutil import now_utc
from views.contexto import (
    Ctx,
    abre_maestra,
    anotar_soporte,
    directorio,
    ejecutar,
    freno_maestra,
    guardar_logo,
    logo_de,
    navegador,
    secreto,
    store_de,
)
from views.ui import encabezado

_PERFILES = {demo.PERFIL_GENERAL: "Negocio general", demo.PERFIL_ESTANCO: "Estanco o licorera (pide mayoría de edad)"}
_NUEVA = "negocio_nueva_clave"


@st.cache_resource(show_spinner=False)
def _limite_maestro() -> auth.LimiteIntentos:
    return auth.LimiteIntentos(max_por_hora=20)


def _base_url() -> str:
    try:
        partes = urlsplit(str(st.context.url))
        return f"{partes.scheme}://{partes.netloc}"  # sin la ruta de la página (/negocios)
    except Exception:  # noqa: BLE001 - sin URL (pruebas o servidor viejo): se muestra solo el parámetro
        return ""


def enlace(slug: str) -> str:
    return f"{_base_url()}/?n={slug}"


def render(ctx: Ctx) -> None:
    encabezado("Negocios", "Un enlace y una clave para cada negocio", "Solo SAVA")
    maestra = secreto("MASTER_PASSWORD")
    if not maestra:
        st.warning("Falta `MASTER_PASSWORD` en los secrets de Streamlit. Agréguela para poder crear negocios "
                   "(ver DEPLOY.md).", icon=":material/key_off:")
        return
    if not st.session_state.get("master_ok"):
        _acceso(ctx)
        return
    _demos()
    _nuevos()
    _lista()
    _nuevo_formulario()


def _acceso(ctx: Ctx) -> None:
    limite, quien = _limite_maestro(), navegador()
    if limite.bloqueado_hasta(quien, now_utc()) is not None or not freno_maestra().abierto():
        st.error("Demasiados intentos. Espere unos minutos.", icon=":material/lock:")
        return
    with st.form("acceso_maestro"):
        clave = st.text_input("Clave maestra de SAVA", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            if abre_maestra(clave):
                anotar_soporte(ctx.store, "Negocios")
                limite.registrar_exito(quien)
                st.session_state["master_ok"] = True
                st.rerun()
            limite.registrar_fallo(quien, now_utc())
            freno_maestra().fallo()
            st.error("Clave incorrecta.")


def _demos() -> None:
    st.subheader("Demos listos", anchor=False)
    st.caption("Ya existen, no hay que crearlos. Entran con la clave de la app (`APP_PASSWORD`), que no se muestra en la portada.")
    for n in tenants.DEMOS.values():
        st.markdown(f"**{n.nombre}** · {_PERFILES[n.perfil]}  \n`{enlace(n.slug)}`")


def _nuevos() -> None:
    nueva = st.session_state.get(_NUEVA)
    if not nueva:
        return
    with st.container(border=True):
        st.success(f"Listo: **{nueva['nombre']}**", icon=":material/check_circle:")
        st.markdown(f"Enlace: `{enlace(nueva['slug'])}`")
        st.markdown(f"Clave: `{nueva['clave']}`")
        st.caption("La clave se muestra solo ahora: en el registro queda cifrada. Cópiela y entréguela al negocio.")
        if st.button("Ya la copié", key="copiada"):
            del st.session_state[_NUEVA]
            st.rerun()


def _lista() -> None:
    negocios = directorio().listar()
    st.subheader("Negocios creados", anchor=False)
    if not negocios:
        st.caption("Todavía no hay negocios creados.")
        return
    if len(negocios) >= tenants.MAX_RECOMENDADO:
        st.warning(f"Stock recomienda hasta {tenants.MAX_RECOMENDADO} negocios por repositorio de datos. "
                   "Para otro negocio, use un repositorio y una app aparte.", icon=":material/dns:")
    for n in negocios:
        with st.expander(f"{n.nombre} · {_PERFILES.get(n.perfil, n.perfil)}" + ("" if n.activo else " · EN PAUSA")):
            st.markdown(f"Enlace: `{enlace(n.slug)}`  \nCarpeta de datos: `{n.carpeta}/`")
            _imagen(n)
            _clave(n)
            _pausa(n)


def _imagen(n: tenants.Negocio) -> None:
    """Imagen del negocio: el color y el logo acordados con el cliente."""
    logo = logo_de(n)
    if logo:
        st.html(f"<img src='{escape(logo)}' alt='Logo de {escape(n.nombre)}' style='max-height:70px;max-width:220px'>")
    with st.form(f"imagen_{n.slug}"):
        color = st.color_picker("Color del negocio", value=n.color or n.paleta.primario, key=f"color_{n.slug}")
        archivo = st.file_uploader("Logo (PNG, JPG o WebP)", type=["png", "jpg", "jpeg", "webp"], key=f"logo_{n.slug}")
        if st.form_submit_button("Guardar color y logo"):
            if ejecutar(lambda: _guardar_imagen(n, color, archivo.getvalue() if archivo else None), "Imagen guardada"):
                st.rerun()


def _guardar_imagen(n: tenants.Negocio, color: str, logo: bytes | None) -> tenants.Negocio:
    if logo:
        guardar_logo(n.slug, logo)
    normal = tenants.paleta_de_perfil(n.perfil).primario
    return directorio().personalizar(n.slug, color="" if color.upper() == normal else color)


def _clave(n: tenants.Negocio) -> None:
    with st.form(f"clave_{n.slug}"):
        propia = st.text_input("Clave nueva (vacío = generar una)", type="password", key=f"k_{n.slug}")
        st.caption("Al cambiarla se cierran las sesiones abiertas con la anterior.")
        if st.form_submit_button("Cambiar la clave"):
            clave = ejecutar(lambda: directorio().nueva_clave(n.slug, propia or None))
            if clave:
                st.session_state[_NUEVA] = {"nombre": n.nombre, "slug": n.slug, "clave": clave}
                st.rerun()


def _pausa(n: tenants.Negocio) -> None:
    if st.button("Pausar el programa" if n.activo else "Reactivar el programa", key=f"pausa_{n.slug}",
                 icon=":material/pause:" if n.activo else ":material/play_arrow:",
                 help="En pausa nadie entra; los datos quedan guardados."):
        if ejecutar(lambda: directorio().activar(n.slug, not n.activo)):
            st.rerun()


def _nuevo_formulario() -> None:
    st.subheader("Nuevo negocio", anchor=False)
    with st.form("nuevo_negocio", clear_on_submit=False):
        nombre = st.text_input("Nombre del negocio", max_chars=60)
        slug = st.text_input("Enlace (opcional)", help="Si lo deja vacío se arma con el nombre: perfumeria-ana.")
        perfil = st.selectbox("Tipo de negocio", list(_PERFILES), format_func=_PERFILES.get)
        propio = st.checkbox("Usar el color del negocio", help="Sin marcar: los colores de siempre del programa.")
        color = st.color_picker("Color acordado con el cliente", value=paleta.SAVA.primario)
        logo = st.file_uploader("Logo (opcional: PNG, JPG o WebP)", type=["png", "jpg", "jpeg", "webp"])
        clave = st.text_input(f"Clave (opcional, mínimo {tenants.CLAVE_MIN} caracteres)", type="password",
                              help="Si la deja vacía, SAVA genera una.")
        con_demo = st.checkbox("Cargar datos de ejemplo", help="Catálogo de estanco y ventas ficticias, para mostrar el programa.")
        if st.form_submit_button("Crear negocio", type="primary"):
            hecho = ejecutar(lambda: _crear(nombre, slug, perfil, clave, con_demo, color if propio else "",
                                          logo.getvalue() if logo else None))
            if hecho:
                st.session_state[_NUEVA] = hecho
                st.rerun()


def _crear(nombre: str, slug: str, perfil: str, clave: str, con_demo: bool, color: str = "",
           logo: bytes | None = None) -> dict[str, str]:
    png = preparar(logo) if logo else None  # un logo dañado se avisa antes de crear nada
    negocio, clave_final = directorio().crear(nombre, slug, perfil, clave or None, color)
    store = store_de(negocio)
    config.guardar(store, {**demo.PERFILES[perfil], "negocio.nombre": negocio.nombre})
    if con_demo:
        demo.cargar_demo(store)
    if png:
        guardar_logo(negocio.slug, png)
    return {"nombre": negocio.nombre, "slug": negocio.slug, "clave": clave_final}
