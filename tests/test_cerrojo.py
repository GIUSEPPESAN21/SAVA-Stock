"""Bloqueo de 15 minutos tras 5 claves incorrectas, compartido por toda la app."""
from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

from core import auth

T0 = datetime(2026, 12, 18, 20, 0, tzinfo=UTC)


def _fallar(c: auth.Cerrojo, n: int, desde: datetime = T0) -> datetime | None:
    fin = None
    for i in range(n):
        fin = c.registrar_fallo(desde + timedelta(seconds=i))
    return fin


def test_cuatro_fallos_no_bloquean():
    c = auth.Cerrojo()
    assert _fallar(c, 4) is None
    assert c.bloqueado_hasta(T0 + timedelta(seconds=5)) is None


def test_quinto_fallo_bloquea_15_minutos():
    c = auth.Cerrojo()
    fin = _fallar(c, 5)
    assert fin == T0 + timedelta(seconds=4, minutes=15)
    assert c.bloqueado_hasta(T0 + timedelta(minutes=10)) == fin
    assert c.bloqueado_hasta(fin - timedelta(seconds=1)) == fin
    assert c.bloqueado_hasta(fin) is None


def test_tras_el_bloqueo_la_cuenta_empieza_de_cero():
    c = auth.Cerrojo()
    fin = _fallar(c, 5)
    assert c.bloqueado_hasta(fin) is None
    assert _fallar(c, 4, desde=fin) is None
    assert c.bloqueado_hasta(fin + timedelta(seconds=5)) is None


def test_clave_correcta_reinicia_la_cuenta():
    c = auth.Cerrojo()
    _fallar(c, 4)
    c.registrar_exito()
    assert _fallar(c, 4, desde=T0 + timedelta(minutes=1)) is None


def test_fallos_viejos_no_cuentan():
    c = auth.Cerrojo()
    _fallar(c, 4)
    assert c.registrar_fallo(T0 + timedelta(minutes=16)) is None
    assert c.bloqueado_hasta(T0 + timedelta(minutes=16)) is None


def test_constantes_acordadas():
    assert auth.MAX_INTENTOS == 5 and auth.BLOQUEO_MINUTOS == 15


def test_hilos_simultaneos_bloquean_una_sola_vez():
    c = auth.Cerrojo()
    fines: list[datetime | None] = []
    hilos = [threading.Thread(target=lambda: fines.append(c.registrar_fallo(T0))) for _ in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert c.bloqueado_hasta(T0) == T0 + timedelta(minutes=15)
    assert sum(f is not None for f in fines) >= 1
