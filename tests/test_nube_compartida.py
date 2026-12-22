"""Varios negocios en un mismo repositorio de datos: nadie se queda sin guardar ni ve una base incompleta."""
from __future__ import annotations

import subprocess
import sys
import textwrap
import threading
from pathlib import Path

import pytest

from core import schema, storage
from core.particionado import ArchivosGitHub, BackendParticionado
from core.storage import BaseNoDisponibleError, ConflictoError, GitHubBackend, Store
from tests.github_falso import GitHubFalso, Respuesta

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _sin_esperas(monkeypatch):
    monkeypatch.setattr(storage.random, "uniform", lambda a, b: 0.02)


def _store(gh: GitHubFalso, slug: str, **kw) -> Store:
    s = Store(BackendParticionado(ArchivosGitHub("u/datos", "tok", session=gh), f"negocios/{slug}"), **kw)
    s.cargar()
    return s


def _anotar(s: Store, clave: str) -> None:
    with s.transaction(f"cambio {clave}") as tx:
        tx.agregar(schema.CONFIG, [{"clave": clave, "valor": "1"}])


def _mover(s: Store, id_: int, fecha: str) -> None:
    with s.transaction(f"mov {id_}") as tx:
        tx.agregar(schema.MOVIMIENTOS, [{"id": id_, "fecha_utc": f"{fecha}T15:00:00+00:00", "fecha_local": fecha,
                                         "sku": "X", "tipo": "entrada", "cantidad": 1, "costo_unitario": 1,
                                         "referencia": "", "nota": ""}])


def test_choque_con_otro_negocio_se_reintenta_y_no_bloquea():
    gh = GitHubFalso()
    s = _store(gh, "ana")
    gh.choques = 3
    _anotar(s, "a")
    assert list(_store(gh, "ana").tabla(schema.CONFIG)["clave"]) == ["a"]


def test_tres_negocios_guardando_a_la_vez_quedan_todos_guardados():
    gh = GitHubFalso(demora=0.01)
    negocios = {n: _store(gh, n, guardar_en_segundo_plano=True) for n in ("ana", "beto", "caro")}

    def trabajar(s: Store) -> None:
        for k in range(6):
            _anotar(s, f"k{k}")
            s.esperar_guardado(0.05)

    hilos = [threading.Thread(target=trabajar, args=(s,)) for s in negocios.values()]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    for nombre, s in negocios.items():
        assert s.esperar_guardado(20), s.estado_sync()
        assert not s.estado_sync().en_conflicto
        assert len(_store(gh, nombre).tabla(schema.CONFIG)) == 6
    assert gh.rechazos  # de verdad chocaron


def test_si_el_archivo_cambio_de_verdad_si_es_conflicto():
    gh = GitHubFalso()
    a, b = _store(gh, "ana"), _store(gh, "ana")
    _anotar(a, "a")
    with pytest.raises(ConflictoError):
        _anotar(b, "b")
    assert list(b.tabla(schema.CONFIG)["clave"]) == ["a"]  # recargó lo que había en la nube


def test_respuesta_perdida_no_se_confunde_con_un_conflicto():
    """El guardado llegó a GitHub pero se cortó internet antes de la respuesta: el siguiente sigue encima."""
    gh = GitHubFalso()
    s = _store(gh, "ana", guardar_en_segundo_plano=True)
    gh.perder_respuesta = 1
    _anotar(s, "a")
    assert s.esperar_guardado(15), s.estado_sync()
    _anotar(s, "b")
    assert s.esperar_guardado(15) and not s.estado_sync().en_conflicto
    assert list(_store(gh, "ana").tabla(schema.CONFIG)["clave"]) == ["a", "b"]


def test_mismo_contenido_ya_guardado_no_falla():
    gh = GitHubFalso()
    b = GitHubBackend("u/datos", "tok", "x.xlsx", session=gh)
    sha = b.save(b"hola", None, "m")
    assert b.save(b"hola", None, "m") == sha


def test_borrar_reintenta_el_choque():
    gh = GitHubFalso()
    archivos = ArchivosGitHub("u/datos", "tok", session=gh)
    sha = archivos.escribir("negocios/ana/x.xlsx", b"1", None, "m")
    gh.choques = 2
    archivos.borrar("negocios/ana/x.xlsx", sha, "m")
    assert gh.archivos == {}


def test_repositorio_siempre_ocupado_avisa_sin_perder_el_cambio():
    gh = GitHubFalso()
    s = _store(gh, "ana")
    gh.choques = 99
    with pytest.raises(BaseNoDisponibleError):
        _anotar(s, "a")
    archivos = ArchivosGitHub("u/datos", "tok", session=gh)
    gh.archivos["y"] = b"1"
    with pytest.raises(BaseNoDisponibleError):
        archivos.borrar("y", storage.sha_git(b"1"), "m")


def test_token_vencido_no_abre_una_base_vacia():
    """GitHub responde 404 cuando el token ya no ve el repositorio privado: no es «negocio sin datos»."""
    gh = GitHubFalso()
    _anotar(_store(gh, "ana"), "a")
    gh.visible = False
    with pytest.raises(BaseNoDisponibleError):
        _store(gh, "ana")
    with pytest.raises(BaseNoDisponibleError):
        GitHubBackend("u/datos", "tok", "SAVA_STOCK_DB.xlsx", session=gh).load()


def test_un_mes_que_no_se_puede_leer_detiene_la_apertura(monkeypatch):
    gh = GitHubFalso()
    s = _store(gh, "ana")
    _mover(s, 1, "2026-11-10")
    _mover(s, 2, "2026-12-10")
    leer = ArchivosGitHub.leer
    monkeypatch.setattr(ArchivosGitHub, "leer",
                        lambda self, r: (None, None) if r.endswith("2026-11.xlsx") else leer(self, r))
    with pytest.raises(BaseNoDisponibleError, match="incompleta"):
        _store(gh, "ana")


def test_limite_de_uso_no_se_reporta_como_token_malo():
    limite = storage.error_http(Respuesta(403, cabeceras={"x-ratelimit-remaining": "0"}), "leer")
    assert "límite" in str(limite) and "token" not in str(limite)
    assert "límite" in str(storage.error_http(Respuesta(429), "leer"))
    assert "token" in str(storage.error_http(Respuesta(403), "leer"))


def test_al_apagar_el_servidor_se_publica_lo_pendiente(tmp_path):
    """Con el tope de 30 s entre guardados, una venta recién hecha no se pierde si la app se reinicia con orden."""
    ruta = tmp_path / "db.xlsx"
    programa = textwrap.dedent(f"""
        from core import schema
        from core.storage import LocalBackend, Store
        s = Store(LocalBackend({str(ruta)!r}), guardar_en_segundo_plano=True, intervalo_minimo=30)
        s.cargar()
        for k in ("a", "b"):
            with s.transaction(k) as tx:
                tx.agregar(schema.CONFIG, [{{"clave": k, "valor": "1"}}])
            if k == "a":
                assert s.esperar_guardado(10)
        assert s.estado_sync().pendiente
    """)
    subprocess.run([sys.executable, "-c", programa], cwd=RAIZ, check=True, timeout=60)
    assert list(Store(storage.LocalBackend(ruta)).tabla(schema.CONFIG)["clave"]) == ["a", "b"]
