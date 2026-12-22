"""Varios negocios en una misma app de SAVA Stock: un Excel por negocio, elegido con `?n=<slug>`.

Cada negocio guarda su base en `negocios/<slug>/` del repositorio de datos (catálogo + un archivo por mes, ver
`core.particionado`) y entra con su propia clave.
El registro de negocios (nombre, perfil y clave con hash) vive en `negocios/_registro.json` del mismo repositorio.
Un negocio solo escribe en su propio archivo, aunque todos compartan el token. Sin Streamlit ni reloj.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import asdict, dataclass, fields, replace

from core import demo, paleta
from core.storage import Backend, ConflictoError

CARPETA = "negocios"
RUTA_REGISTRO = f"{CARPETA}/_registro.json"
MAX_RECOMENDADO = 3  # negocios por repositorio de datos (Basic y Stock)
CLAVE_MIN = 10
CLAVE_MAX = 64
_ITERACIONES = 600_000  # OWASP para PBKDF2-SHA256; los hash viejos se siguen leyendo con las suyas
RECARGA_MINIMA_S = 15  # enlaces inventados no pueden gastar el límite de consultas a GitHub
_ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O, 1/l/I
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
_RESERVADOS = {"admin", "negocios", "registro", "sava", "api", "static", "app", "demo"}


class NegocioError(ValueError):
    """Dato inválido o negocio repetido (mensaje listo para mostrar)."""


@dataclass(frozen=True)
class Negocio:
    slug: str
    nombre: str
    perfil: str = demo.PERFIL_GENERAL
    es_demo: bool = False  # demo de SAVA: Ajustes bloqueados y la base se regenera cada día
    clave_hash: str = ""  # vacío = usa la clave compartida de la app (APP_PASSWORD)
    color: str = ""  # color de marca #RRGGBB; vacío = el del tipo de negocio (azul SAVA en el general)
    logo: str = ""  # versión del logo guardado en `ruta_logo`; vacío = sin logo
    activo: bool = True  # en pausa no deja entrar, pero no borra nada

    @property
    def paleta(self) -> paleta.Paleta:
        if self.color:
            return paleta.de_color(self.color)
        return paleta_de_perfil(self.perfil)

    @property
    def ruta_logo(self) -> str:
        return f"{self.carpeta}/logo.png"

    @property
    def carpeta(self) -> str:
        """Carpeta del negocio: `catalogo.xlsx` y un archivo por mes en `operacion/`."""
        return f"{CARPETA}/{self.slug}"

    @property
    def ruta(self) -> str:
        """Libro de un solo archivo de versiones anteriores (solo se lee, para no perder datos)."""
        return ruta_de(self.slug)


def paleta_de_perfil(perfil: str) -> paleta.Paleta:
    return paleta.VINO if perfil == demo.PERFIL_ESTANCO else paleta.SAVA


# Demos que existen siempre sin crearlas. Stock no tiene ninguna aparte: su demo es la app principal (sin `?n=`).
DEMOS: dict[str, Negocio] = {}


def ruta_de(slug: str) -> str:
    return f"{CARPETA}/{slug}.xlsx"


def slugify(texto: str) -> str:
    """«Perfumería Doña Ana» -> «perfumeria-dona-ana»."""
    tabla = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
    limpio = re.sub(r"[^a-z0-9]+", "-", texto.translate(tabla).lower()).strip("-")
    return limpio[:40].strip("-")


def validar_slug(slug: str) -> str:
    slug = slug.strip().lower()
    if not _SLUG.match(slug):
        raise NegocioError("El enlace debe tener 1 a 40 letras minúsculas, números o guiones (sin espacios).")
    if slug in _RESERVADOS or slug in DEMOS:
        raise NegocioError(f"«{slug}» está reservado. Elija otro nombre para el enlace.")
    return slug


def validar_clave(clave: str) -> str:
    if not CLAVE_MIN <= len(clave) <= CLAVE_MAX:
        raise NegocioError(f"La clave debe tener entre {CLAVE_MIN} y {CLAVE_MAX} caracteres.")
    if not clave.strip() or clave != clave.strip():
        raise NegocioError("La clave no puede empezar ni terminar con espacios.")
    return clave


def generar_clave() -> str:
    return "".join(secrets.choice(_ALFABETO) for _ in range(10))


def hashear(clave: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, _ITERACIONES)
    return f"pbkdf2${_ITERACIONES}${sal.hex()}${h.hex()}"


def verificar(clave: str, almacenada: str) -> bool:
    """Compara en tiempo constante contra un hash `pbkdf2$...`. Un hash vacío o dañado nunca entra."""
    if not clave or not almacenada.startswith("pbkdf2$"):
        return False
    try:
        _, iteraciones, sal, esperado = almacenada.split("$")
        h = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), int(iteraciones))
    except ValueError:
        return False
    return hmac.compare_digest(h.hex(), esperado)


def validar_perfil(perfil: str) -> str:
    if perfil not in demo.PERFILES:
        raise NegocioError("Elija un tipo de negocio de la lista.")
    return perfil


class Directorio:
    """Registro de negocios sobre un `Backend` de bytes (el mismo que guarda los libros de Excel)."""

    def __init__(self, backend: Backend) -> None:
        self._backend = backend
        self._negocios: dict[str, Negocio] = {}
        self._sha: str | None = None
        self._leido = 0.0  # hora (monotónica) de la última lectura por un enlace desconocido
        self.recargar()

    def recargar(self) -> None:
        data, self._sha = self._backend.load()
        crudo = json.loads(data.decode("utf-8")) if data else {}
        conocidos = {f.name for f in fields(Negocio)}
        self._negocios = {n["slug"]: Negocio(**{k: v for k, v in n.items() if k in conocidos})
                          for n in crudo.get("negocios", [])}

    def _guardar(self, mensaje: str) -> None:
        cuerpo = {"version": 1, "negocios": [asdict(n) for n in self._negocios.values()]}
        data = json.dumps(cuerpo, ensure_ascii=False, indent=2).encode("utf-8")
        self._sha = self._backend.save(data, self._sha, mensaje)

    def _con_reintento(self, cambio, mensaje: str):
        """Aplica `cambio` sobre lo último guardado; si otro lo cambió a la vez, reintenta con lo nuevo."""
        for _ in range(3):
            resultado = cambio()
            try:
                self._guardar(mensaje)
                return resultado
            except ConflictoError:
                self.recargar()
        raise NegocioError("Otra persona cambió el registro al mismo tiempo. Intente de nuevo.")

    def obtener(self, slug: str) -> Negocio | None:
        slug = (slug or "").strip().lower()
        if slug in DEMOS:
            return DEMOS[slug]
        if slug not in self._negocios and _SLUG.match(slug) and self._puede_releer():
            self.recargar()  # otro proceso pudo crearlo
        return self._negocios.get(slug)

    def _puede_releer(self) -> bool:
        ahora = time.monotonic()
        if self._leido and ahora - self._leido < RECARGA_MINIMA_S:
            return False
        self._leido = ahora
        return True

    def listar(self) -> list[Negocio]:
        return sorted(self._negocios.values(), key=lambda n: n.nombre.lower())

    def crear(self, nombre: str, slug: str, perfil: str, clave: str | None = None,
              color: str = "") -> tuple[Negocio, str]:
        """Crea el negocio. Devuelve (negocio, clave en texto): la clave solo se ve ahora, luego queda el hash."""
        nombre = " ".join(nombre.split())
        if not nombre or len(nombre) > 60:
            raise NegocioError("Escriba el nombre del negocio (máximo 60 caracteres).")
        slug = validar_slug(slug or slugify(nombre))
        validar_perfil(perfil)
        clave = validar_clave(clave) if clave else generar_clave()
        negocio = Negocio(slug, nombre, perfil, False, hashear(clave), color=_color(color))

        def cambio() -> Negocio:
            if slug in self._negocios:
                raise NegocioError(f"Ya existe un negocio con el enlace «{slug}».")
            self._negocios[slug] = negocio
            return negocio

        self.recargar()
        return self._con_reintento(cambio, f"Crea negocio {slug}"), clave

    def _cambiar(self, slug: str, mensaje: str, **campos) -> Negocio:
        def cambio() -> Negocio:
            actual = self._negocios.get(slug)
            if actual is None:
                raise NegocioError("Ese negocio no existe.")
            self._negocios[slug] = replace(actual, **campos)
            return self._negocios[slug]

        self.recargar()
        return self._con_reintento(cambio, mensaje)

    def nueva_clave(self, slug: str, clave: str | None = None) -> str:
        """Cambia la clave. Las sesiones abiertas con la anterior se cierran solas."""
        clave = validar_clave(clave) if clave else generar_clave()
        self._cambiar(slug, f"Nueva clave de {slug}", clave_hash=hashear(clave))
        return clave

    def personalizar(self, slug: str, color: str | None = None, logo: str | None = None) -> Negocio:
        """Color y logo acordados con el cliente. `None` = no tocar; vacío = volver a lo normal."""
        campos = {}
        if color is not None:
            campos["color"] = _color(color)
        if logo is not None:
            campos["logo"] = logo
        return self._cambiar(slug, f"Imagen de {slug}", **campos)

    def activar(self, slug: str, activo: bool) -> Negocio:
        """Pausa o reactiva un negocio. En pausa nadie entra, pero los datos quedan intactos."""
        return self._cambiar(slug, f"{'Activa' if activo else 'Pausa'} {slug}", activo=activo)


def _color(color: str) -> str:
    try:
        return paleta.validar_color(color)
    except ValueError as exc:
        raise NegocioError(str(exc)) from exc
