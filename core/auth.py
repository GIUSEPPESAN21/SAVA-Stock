"""Acceso al programa con una clave de administrador guardada en los secrets.

SAVA Stock incluye un solo acceso (una clave para el negocio). Los
usuarios por rol (vendedor, administrador) vienen con planes superiores.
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


ESPERA_MINUTOS = 5
MAX_POR_HORA = 60
SESION_HORAS = 12  # la sesión dura 12 horas desde que se ingresa la clave (core/sesion.py); 10 = cambiar aquí


class LimiteIntentos:
    """Freno a quien prueba claves, sin dejar al negocio por fuera.

    - Por navegador: tras ``MAX_INTENTOS`` claves malas en ``ESPERA_MINUTOS`` minutos, ESE navegador espera.
      Un desconocido con el enlace ya no puede bloquear a todos fallando cinco veces.
    - Por negocio: más de ``MAX_POR_HORA`` claves malas en una hora (alguien probando con muchas pestañas)
      frena los accesos nuevos hasta que baje la cuenta. Quien ya estaba adentro sigue trabajando.

    La hora se inyecta (UTC con zona).
    """

    def __init__(self, max_intentos: int = MAX_INTENTOS, minutos: int = ESPERA_MINUTOS,
                 max_por_hora: int = MAX_POR_HORA) -> None:
        self._max, self._ventana, self._max_total = max_intentos, timedelta(minutes=minutos), max_por_hora
        self._hora = timedelta(hours=1)
        self._por_navegador: dict[str, list[datetime]] = {}
        self._total: list[datetime] = []
        self._lock = threading.Lock()

    def _limpiar(self, ahora: datetime) -> None:
        self._total = [t for t in self._total if t > ahora - self._hora]
        vivos = {n: [t for t in f if t > ahora - self._ventana] for n, f in self._por_navegador.items()}
        self._por_navegador = {n: f for n, f in vivos.items() if f}

    def bloqueado_hasta(self, navegador: str, ahora: datetime) -> datetime | None:
        """Hora desde la que se puede volver a intentar, o ``None`` si se puede ya."""
        with self._lock:
            self._limpiar(ahora)
            fallos = self._por_navegador.get(navegador, [])
            if len(fallos) >= self._max:
                return fallos[-self._max] + self._ventana
            if len(self._total) >= self._max_total:
                return self._total[-self._max_total] + self._hora
            return None

    def registrar_fallo(self, navegador: str, ahora: datetime) -> None:
        with self._lock:
            self._limpiar(ahora)
            self._por_navegador.setdefault(navegador, []).append(ahora)
            self._total.append(ahora)

    def registrar_exito(self, navegador: str) -> None:
        with self._lock:
            self._por_navegador.pop(navegador, None)


def huella_clave(configurada: str) -> str:
    """Marca de la clave vigente: si la clave cambia, las sesiones abiertas con la anterior se cierran."""
    return hashlib.sha256(f"sava-sesion:{configurada}".encode()).hexdigest()[:16]


def sesion_vencida(ultimo_uso: datetime | None, ahora: datetime, horas: int = SESION_HORAS) -> bool:
    """Una pestaña olvidada en el mostrador pide la clave de nuevo tras ``horas`` sin uso."""
    return ultimo_uso is None or ahora - ultimo_uso > timedelta(hours=horas)
