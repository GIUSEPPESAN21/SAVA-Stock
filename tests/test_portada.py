"""La portada de acceso (igual en los tres programas) nunca se cae."""
from pathlib import Path

from core import sava
from views import portada

RAIZ = Path(__file__).resolve().parent.parent


def _logo() -> Path:
    for ruta in ("assets/logo_blanco.png", "assets/sava-claro.png", "assets/brand/sava-logo-blanco.png"):
        if (RAIZ / ruta).exists():
            return RAIZ / ruta
    raise AssertionError("falta el logo blanco de SAVA")


def test_hero_muestra_plan_y_nivel():
    html = portada.hero_html(_logo())
    assert sava.PRODUCTO in html and "sp-nivel" in html and "funciones y servicios" in html


def test_sin_nivel_plan_no_se_cae(monkeypatch):
    # Un servidor con una versión vieja de core.sava en memoria no debe tumbar el acceso.
    monkeypatch.delattr(sava, "nivel_plan")
    html = portada.hero_html(_logo())
    assert sava.PRODUCTO in html and "sp-nivel" not in html
