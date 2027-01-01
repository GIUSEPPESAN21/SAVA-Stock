"""El programa de un cliente lleva su marca; SAVA aparece solo en la tarjeta del pie. Las demos no cambian."""
import io

import pytest
import streamlit as st
from PIL import Image

from tests.test_ui_negocios import _app, _entrar, _todo_el_texto
from views import contexto, marca_cliente


@pytest.fixture(autouse=True)
def _limpio():
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def _crear(logo: bool = True):
    contexto.directorio().crear("Tienda Ana", "ana", "general", "clave-de-ana-1", color="#0f766e")
    if logo:
        buf = io.BytesIO()
        Image.new("RGB", (900, 300), "#0F766E").save(buf, "PNG")
        contexto.guardar_logo("ana", buf.getvalue())


def _barra(at) -> str:
    return " ".join(str(getattr(e, "value", "")) + str(e.proto) for e in at.sidebar)


def test_iniciales():
    assert marca_cliente.iniciales("Tienda de Ana") == "TA"
    assert marca_cliente.iniciales("Ana") == "A" and marca_cliente.iniciales("") == "•"


def test_el_nombre_no_inyecta_html():
    html = marca_cliente.hero_html(marca_cliente.Marca("<script>x</script>"))
    assert "<script>" not in html


@pytest.mark.parametrize("logo", [True, False])
def test_la_entrada_del_cliente_lleva_su_marca_y_no_el_plan(logo):
    _crear(logo)
    texto = _todo_el_texto(_app("ana"))
    assert "Tienda Ana" in texto and "Plan SAVA" not in texto and "· Acceso seguro" not in texto
    assert ("class=\\'mc-logo\\'" in texto or "class='mc-logo'" in texto) is logo
    assert "--sb-primario:#0F766E" in texto


def test_por_dentro_el_menu_es_del_cliente_y_sava_va_al_pie():
    _crear()
    at = _entrar(_app("ana"), "clave-de-ana-1")
    barra = _barra(at)
    assert "mc-menu" in barra and "Tienda Ana" in barra
    assert "Plan SAVA" not in barra and "Da clic aquí" not in barra
    assert "Da clic aquí" in " ".join(str(e.proto) for e in at.main)  # la tarjeta del pie


@pytest.mark.parametrize("slug", ["", "perfumes-demo"])
def test_las_demos_de_sava_no_cambian(slug):
    if slug and contexto.directorio().obtener(slug) is None:
        pytest.skip("este programa no trae esa demo")
    at = _app(slug, APP_PASSWORD="clave-de-prueba")
    assert "Plan SAVA" in _todo_el_texto(at) and "mc-logo" not in _todo_el_texto(at)
    at.session_state["autenticado"] = slug or "_"
    _entrar(at, "clave-de-prueba") if at.text_input else at.run()
    assert "Plan SAVA" in _barra(at) and "Da clic aquí" in _barra(at)


def test_el_nombre_escrito_en_ajustes_manda_y_el_de_fabrica_no():
    ana, _ = contexto.directorio().crear("Tienda Ana", "ana", "general", "clave-de-ana-1")
    visible = marca_cliente.nombre_visible
    assert visible(ana, "Ana Sede Norte", True) == "Ana Sede Norte"
    assert visible(ana, "Mi negocio", False) == visible(ana, "", False) == visible(ana, "Tienda demo", True) == "Tienda Ana"
    assert visible(None, "Mi tienda", False) == "Mi tienda"
