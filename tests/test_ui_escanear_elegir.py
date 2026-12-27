"""Escanear con el celular elige el producto en Entrada, Ajuste y Editar, y busca en Existencias (sin navegador).

El componente de la cámara no corre aquí: se reemplaza por uno falso que «lee» `_codigo_falso` una sola vez.
Mismo archivo en SAVA Stock y SAVA Basic.
"""
from __future__ import annotations

from streamlit.testing.v1 import AppTest

from core import schema

_PLANTILLA = """
import streamlit as st
from core import config, demo
from core.storage import MemoryBackend, Store
from views.contexto import Ctx
from views import inventario

inventario.escaner = lambda clave, paleta, foto=True, texto_boton="": st.session_state.pop("_codigo_falso", "")
if "store" not in st.session_state:
    s = Store(MemoryBackend())
    demo.cargar_demo(s)
    st.session_state["store"] = s
s = st.session_state["store"]
inventario.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False))
"""


def _inventario(pestana: str) -> AppTest:
    at = AppTest.from_string(_PLANTILLA, default_timeout=90)
    at.run()
    at.session_state["inv_tab"] = pestana
    at.run()
    assert not at.exception, at.exception
    return at


def _con_codigo(at: AppTest):
    productos = at.session_state["store"].tabla(schema.PRODUCTOS)
    con = productos[(productos["activo"] == 1) & (productos["codigo_barras"].astype(str).str.len() >= 8)]
    return con.iloc[0]


def test_escanear_elige_el_producto_en_ajuste_por_conteo():
    at = _inventario("Ajuste por conteo")
    p = _con_codigo(at)
    at.toggle(key="sel_ajuste_camara").set_value(True).run()
    at.session_state["_codigo_falso"] = str(p["codigo_barras"])
    at.run()
    assert not at.exception, at.exception
    assert f"({p['sku']})" in at.selectbox(key="sel_ajuste").value


def test_codigo_que_no_existe_avisa_y_no_elige():
    at = _inventario("Entrada de mercancía")
    at.toggle(key="sel_entrada_camara").set_value(True).run()
    at.session_state["_codigo_falso"] = "7709999999999"
    at.run()
    assert not at.exception, at.exception
    assert at.selectbox(key="sel_entrada").value is None
    assert any("no está en ningún producto" in w.value for w in at.warning)


def test_escanear_busca_en_existencias():
    at = _inventario("Existencias")
    p = _con_codigo(at)
    at.toggle(key="inv_buscar_camara").set_value(True).run()
    at.session_state["_codigo_falso"] = str(p["codigo_barras"])
    at.run()
    assert not at.exception, at.exception
    assert at.text_input(key="inv_buscar").value == str(p["codigo_barras"])
