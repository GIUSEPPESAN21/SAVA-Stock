"""Sesión que sobrevive a recargar la página: dura ``SESION_HORAS`` (12) desde que se ingresa la clave.

Al entrar se guarda en el navegador una *ficha* firmada (cookie). La ficha **no lleva la clave**: lleva el negocio
(`?n=`), una huella de la clave vigente (HMAC con el secreto del servidor, no sirve para adivinar la clave), la hora
de entrada y un número al azar. Todo va firmado con HMAC-SHA256 y un secreto que solo conoce el servidor.

Al recargar, la app lee la ficha y deja pasar solo si:

- la firma es correcta (nadie la editó) y la ficha es de **este** negocio (la de un negocio no abre otro),
- no han pasado ``SESION_HORAS`` desde que entró ni ``SESION_HORAS`` sin uso,
- no se cerró con «Salir» (ficha anulada en el servidor),
- la clave del negocio sigue siendo la misma (si la cambian, todas las fichas viejas dejan de servir).

Cumplidas las horas, quien estaba trabajando ve un aviso y tiene ``GRACIA`` minutos para terminar; luego se cierra.
Sin Streamlit: la hora llega como segundos UTC desde la pantalla.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
from dataclasses import asdict, dataclass

from core.auth import SESION_HORAS

DURACION = SESION_HORAS * 3600  # segundos: máximo de la sesión y máximo sin uso
GRACIA = 30 * 60  # tras el aviso de las horas cumplidas, se cierra sola a la media hora
MAX_TOKEN = 600  # una ficha real mide ~200 caracteres; más larga = basura, ni se intenta leer
PREFIJO_COOKIE = "sava_sesion_"
VERSION = 1

VIGENTE = "vigente"
AVISO = "aviso"  # cumplió las horas: se pide terminar y volver a entrar
CERRADA = "cerrada"

_NO_PERMITIDO = re.compile(r"[^a-z0-9-]")


@dataclass(frozen=True)
class Ficha:
    negocio: str  # enlace `?n=` del negocio ("_" = el negocio principal de la app)
    huella: str  # huella de la clave vigente: si cambia la clave, la ficha no sirve
    inicio: int  # hora de entrada (segundos UTC)
    nonce: str
    v: int = VERSION


def clave_negocio(slug: str) -> str:
    """Nombre interno del negocio en la sesión: el enlace, o «_» para el negocio principal."""
    return slug or "_"


def nombre_cookie(slug: str) -> str:
    """Una cookie por negocio (solo letras, números y guiones): entrar a un negocio no pisa la sesión de otro."""
    limpio = _NO_PERMITIDO.sub("", (slug or "").lower())[:40]
    return PREFIJO_COOKIE + (limpio or "_")


def secreto_desde(*partes: str) -> bytes:
    """Secreto de firma sacado de los secrets del servidor (nunca del navegador)."""
    return hashlib.sha256(("sava-sesion\x00" + "\x00".join(partes)).encode()).digest()


def huella(configurada: str, secreto: bytes) -> str:
    """Huella de la clave vigente, con el secreto del servidor: cambia si cambia la clave y no la revela."""
    return hmac.new(secreto, f"huella\x00{configurada}".encode(), hashlib.sha256).hexdigest()[:32]


def nueva(negocio: str, configurada: str, secreto: bytes, ahora: int) -> Ficha:
    return Ficha(negocio=negocio, huella=huella(configurada, secreto), inicio=int(ahora),
                 nonce=secrets.token_urlsafe(12))


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _desde_b64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _firma(cuerpo: str, secreto: bytes) -> str:
    return _b64(hmac.new(secreto, cuerpo.encode(), hashlib.sha256).digest())


def firmar(ficha: Ficha, secreto: bytes) -> str:
    cuerpo = _b64(json.dumps(asdict(ficha), separators=(",", ":"), sort_keys=True).encode())
    return f"{cuerpo}.{_firma(cuerpo, secreto)}"


def leer(token: str | None, secreto: bytes) -> Ficha | None:
    """La ficha si la firma es válida; None si falta, es muy larga, está dañada o la editaron."""
    if not token or len(token) > MAX_TOKEN or token.count(".") != 1:
        return None
    cuerpo, firma = token.split(".")
    if not hmac.compare_digest(firma.encode(), _firma(cuerpo, secreto).encode()):
        return None
    try:
        datos = json.loads(_desde_b64(cuerpo))
        ficha = Ficha(negocio=str(datos["negocio"]), huella=str(datos["huella"]), inicio=int(datos["inicio"]),
                      nonce=str(datos["nonce"]), v=int(datos["v"]))
    except (ValueError, KeyError, TypeError):
        return None
    return ficha if ficha.v == VERSION else None


def estado(inicio: int, ultimo_uso: int, ahora: int) -> str:
    """vigente, aviso (cumplió las horas: terminar y volver a entrar) o cerrada."""
    if ahora < inicio - 300:  # reloj imposible: ficha del futuro
        return CERRADA
    if ahora - ultimo_uso > DURACION:
        return CERRADA  # demasiadas horas sin uso
    if ahora - inicio >= DURACION + GRACIA:
        return CERRADA
    if ahora - inicio >= DURACION:
        return AVISO
    return VIGENTE


def segundos_restantes(ficha: Ficha, ahora: int) -> int:
    """Vida que le queda a la cookie en el navegador (hasta cumplir las horas de la sesión)."""
    return max(0, ficha.inicio + DURACION - int(ahora))


class Anuladas:
    """Fichas cerradas con «Salir»: dejan de servir aunque el navegador (o alguien que la copió) aún la tenga."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hasta: dict[str, int] = {}

    def anular(self, ficha: Ficha) -> None:
        with self._lock:
            self._hasta[ficha.nonce] = ficha.inicio + DURACION + GRACIA

    def anulada(self, ficha: Ficha, ahora: int) -> bool:
        with self._lock:
            self._hasta = {n: h for n, h in self._hasta.items() if h > ahora}
            return ficha.nonce in self._hasta


def sigue_valida(ficha: Ficha, secreto: bytes, anuladas: Anuladas, negocio: str, configurada: str,
                 ahora: int) -> bool:
    """Mismo negocio, clave sin cambiar y sin «Salir». (El tiempo se mira aparte con ``estado``.)"""
    if not configurada or not hmac.compare_digest(ficha.negocio.encode(), negocio.encode()):
        return False
    if not hmac.compare_digest(ficha.huella.encode(), huella(configurada, secreto).encode()):
        return False
    return not anuladas.anulada(ficha, ahora)


def validar(token: str | None, secreto: bytes, anuladas: Anuladas, negocio: str, configurada: str,
            ahora: int) -> tuple[Ficha | None, bool]:
    """Ficha válida para retomar la sesión al recargar la página, y si se rechazó por las horas cumplidas."""
    ficha = leer(token, secreto)
    if ficha is None or not sigue_valida(ficha, secreto, anuladas, negocio, configurada, ahora):
        return None, False
    if estado(ficha.inicio, ahora, ahora) != VIGENTE:
        return None, True
    return ficha, False


def _atributos(max_age: int) -> str:
    return f"; path=/; max-age={max(0, int(max_age))}; SameSite=Lax"


def script_guardar(nombre: str, token: str, max_age: int) -> str:
    """Guarda la ficha en una cookie del navegador (solo la ficha firmada, nunca la clave). `Secure` en https."""
    return (f"<script>(() => {{ const s = location.protocol === 'https:' ? '; Secure' : ''; "
            f"document.cookie = {json.dumps(nombre)} + '=' + {json.dumps(token)} + "
            f"{json.dumps(_atributos(max_age))} + s; }})();</script>")


def script_borrar(nombre: str) -> str:
    return (f"<script>(() => {{ const s = location.protocol === 'https:' ? '; Secure' : ''; "
            f"document.cookie = {json.dumps(nombre)} + '=' + {json.dumps(_atributos(0))} + s; }})();</script>")
