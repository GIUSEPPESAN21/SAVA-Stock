"""Acceso al programa con una clave de administrador guardada en los secrets.

La suscripción incluye un solo acceso. Los usuarios por rol (vendedor,
administrador) vienen con la licencia de SAVA Stock.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
from datetime import datetime, timedelta

MAX_INTENTOS = 5


def clave_valida(ingresada: str, configurada: str) -> bool:
    """Compara en tiempo constante. Acepta la clave en texto o como `sha256:<hex>`."""
    if not configurada or not ingresada:
        return False
    if configurada.startswith("sha256:"):
        digest = hashlib.sha256(ingresada.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, configurada.removeprefix("sha256:").strip().lower())
    return hmac.compare_digest(ingresada.encode("utf-8"), configurada.encode("utf-8"))


BLOQUEO_MINUTOS = 15


class Cerrojo:
    """Límite de intentos para todo el servidor: sobrevive a recargar la página o abrir otra pestaña.

    Tras ``MAX_INTENTOS`` claves incorrectas dentro de ``BLOQUEO_MINUTOS``, nadie entra durante
    ``BLOQUEO_MINUTOS``. Una clave correcta reinicia la cuenta. La hora se inyecta (UTC con zona).
    """

    def __init__(self, max_intentos: int = MAX_INTENTOS, minutos: int = BLOQUEO_MINUTOS) -> None:
        self._max = max_intentos
        self._duracion = timedelta(minutes=minutos)
        self._fallos: list[datetime] = []
        self._hasta: datetime | None = None
        self._lock = threading.Lock()

    def bloqueado_hasta(self, ahora: datetime) -> datetime | None:
        """Hora en que se levanta el bloqueo, o ``None`` si se puede intentar."""
        with self._lock:
            if self._hasta is not None and ahora >= self._hasta:
                self._hasta = None
            return self._hasta

    def registrar_fallo(self, ahora: datetime) -> datetime | None:
        """Anota una clave incorrecta. Devuelve la hora de fin si este fallo activó el bloqueo."""
        with self._lock:
            desde = ahora - self._duracion
            self._fallos = [t for t in self._fallos if t > desde]
            self._fallos.append(ahora)
            if len(self._fallos) >= self._max:
                self._fallos.clear()
                self._hasta = ahora + self._duracion
                return self._hasta
            return None

    def registrar_exito(self) -> None:
        with self._lock:
            self._fallos.clear()
