"""Límite de intentos por navegador, sesión que vence y clave que cierra sesiones."""
from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta

from core import auth

T0 = datetime(2026, 12, 18, 20, 0, tzinfo=UTC)


def _fallar(c: auth.LimiteIntentos, n: int, navegador: str = "a", desde: datetime = T0) -> None:
    for i in range(n):
        c.registrar_fallo(navegador, desde + timedelta(seconds=i))


def test_cinco_fallos_frenan_solo_a_ese_navegador():
    c = auth.LimiteIntentos()
    _fallar(c, 4)
    assert c.bloqueado_hasta("a", T0 + timedelta(seconds=5)) is None
    _fallar(c, 1, desde=T0 + timedelta(seconds=4))
    ahora = T0 + timedelta(seconds=5)
    assert c.bloqueado_hasta("a", ahora) == T0 + timedelta(minutes=5)
    assert c.bloqueado_hasta("b", ahora) is None  # el dueño, en otro equipo, entra normal
    assert c.bloqueado_hasta("a", T0 + timedelta(minutes=5, seconds=1)) is None


def test_muchas_pestanas_tambien_se_frenan():
    c = auth.LimiteIntentos()
    for i in range(auth.MAX_POR_HORA):
        c.registrar_fallo(f"pestaña{i}", T0 + timedelta(seconds=i))
    assert c.bloqueado_hasta("nueva", T0 + timedelta(minutes=2)) == T0 + timedelta(hours=1)
    assert c.bloqueado_hasta("nueva", T0 + timedelta(hours=1, seconds=1)) is None


def test_la_clave_correcta_reinicia_la_cuenta_del_navegador():
    c = auth.LimiteIntentos()
    _fallar(c, 4)
    c.registrar_exito("a")
    _fallar(c, 4, desde=T0 + timedelta(seconds=10))
    assert c.bloqueado_hasta("a", T0 + timedelta(seconds=20)) is None


def test_intentos_en_paralelo_no_se_escapan():
    c = auth.LimiteIntentos()
    hilos = [threading.Thread(target=c.registrar_fallo, args=("a", T0)) for _ in range(20)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert c.bloqueado_hasta("a", T0) is not None


def test_sesion_vence_por_inactividad():
    assert auth.sesion_vencida(None, T0)
    assert not auth.sesion_vencida(T0, T0 + timedelta(hours=auth.SESION_HORAS))
    assert auth.sesion_vencida(T0, T0 + timedelta(hours=auth.SESION_HORAS, minutes=1))


def test_huella_cambia_con_la_clave_y_no_la_revela():
    a = auth.huella_clave("clave-uno-1")
    assert a == auth.huella_clave("clave-uno-1") != auth.huella_clave("clave-dos-2")
    assert "clave" not in a and len(a) == 16
