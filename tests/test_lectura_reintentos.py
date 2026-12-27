"""La base no se «cae» por un corte de red de un segundo: las lecturas se reintentan solas."""
import pytest
import requests

from core import storage
from core.storage import BaseNoDisponibleError, leer_con_reintentos


class _R:
    def __init__(self, codigo: int) -> None:
        self.status_code = codigo


class _Http:
    def __init__(self, *salidas) -> None:
        self.salidas = list(salidas)
        self.llamadas = 0

    def get(self, url, timeout=None, **kwargs):
        self.llamadas += 1
        assert timeout  # nunca una lectura sin límite de tiempo
        salida = self.salidas.pop(0)
        if isinstance(salida, Exception):
            raise salida
        return _R(salida)


@pytest.fixture(autouse=True)
def _sin_espera(monkeypatch):
    monkeypatch.setattr(storage, "pausa_reintento", lambda intento: None)


def test_un_corte_de_red_se_reintenta_y_lee():
    http = _Http(requests.ConnectionError("corte"), 200)
    assert leer_con_reintentos(http, "u").status_code == 200
    assert http.llamadas == 2


def test_github_caido_un_momento_se_reintenta():
    http = _Http(502, 429, 200)
    assert leer_con_reintentos(http, "u").status_code == 200
    assert http.llamadas == 3


def test_sin_red_del_todo_avisa_claro():
    http = _Http(*(requests.Timeout("lento") for _ in range(3)))
    with pytest.raises(BaseNoDisponibleError, match="Sin conexión"):
        leer_con_reintentos(http, "u")
    assert http.llamadas == 3


def test_respuestas_que_no_se_arreglan_solas_no_se_repiten():
    for codigo in (401, 403, 404):
        http = _Http(codigo)
        assert leer_con_reintentos(http, "u").status_code == codigo
        assert http.llamadas == 1


def test_si_github_sigue_caido_se_entrega_la_ultima_respuesta():
    http = _Http(500, 500, 503)
    assert leer_con_reintentos(http, "u").status_code == 503
