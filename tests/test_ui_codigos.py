"""Pantallas nuevas: crear producto con código de barras, vender escaneando y vender por kilo (sin navegador).

Mismo archivo en SAVA Stock y SAVA Basic.
"""
from __future__ import annotations

from streamlit.testing.v1 import AppTest

from core import codigos, openfoodfacts, schema
from core.inventario import ProductoNuevo, crear_producto

_PLANTILLA = """
import streamlit as st
from core import config, demo
from core.storage import MemoryBackend, Store
from views.contexto import Ctx
from views import {modulo}

if "store" not in st.session_state:
    s = Store(MemoryBackend())
    demo.cargar_demo(s)
    st.session_state["store"] = s
s = st.session_state["store"]
{modulo}.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False))
"""


def _vista(modulo: str) -> AppTest:
    at = AppTest.from_string(_PLANTILLA.format(modulo=modulo), default_timeout=90)
    at.run()
    assert not at.exception, at.exception
    return at


def _con_queso(at: AppTest) -> str:
    """Agrega a la demo un producto por kilo con código de artículo de balanza 00123."""
    sku = crear_producto(at.session_state["store"], ProductoNuevo(
        "Queso de prueba", "Otros", "", 18000, 12000, codigo_barras="123", stock_inicial=5000, unidad_venta="kg"))
    at.run()  # la pantalla vuelve a leer el catálogo (como al abrirla después de crear el producto)
    return sku


def test_crear_con_codigo_existente_abre_el_producto():
    at = _vista("inventario")
    at.session_state["inv_tab"] = "Crear con código de barras"
    at.run()
    p = at.session_state["store"].tabla(schema.PRODUCTOS)
    con_codigo = p[p["codigo_barras"] != ""].iloc[0]
    at.text_input(key="cb_codigo").input(str(con_codigo["codigo_barras"])).run()
    assert not at.exception, at.exception
    assert any("ya es de" in s.value for s in at.success)
    next(b for b in at.button if b.label == "Abrir el producto para editarlo").click().run()
    assert not at.exception, at.exception
    assert at.session_state["inv_tab"] == "Editar producto"
    assert at.session_state["sel_editar"].endswith(f"({con_codigo['sku']})")


def test_crear_con_codigo_nuevo_usa_la_sugerencia_y_guarda():
    codigo = codigos.con_control("770999999999")
    at = _vista("inventario")
    at.session_state["inv_tab"] = "Crear con código de barras"
    # Respuesta ya consultada (en las pruebas no hay red): así se ve lo que muestra la pantalla.
    at.session_state[f"cb_off_{codigo}"] = openfoodfacts.Consulta(openfoodfacts.ENCONTRADO, openfoodfacts.ProductoOFF(
        codigo, "Gaseosa de prueba", "Marca Ficticia", "400 ml", "", ("en:beverages",)))
    at.run()
    at.text_input(key="cb_codigo").input(codigo).run()
    assert not at.exception, at.exception
    assert at.text_input(key=f"cb_{codigo}_nombre").value == "Marca Ficticia Gaseosa de prueba"
    assert at.text_input(key=f"cb_{codigo}_pres").value == "400 ml"
    assert any(openfoodfacts.CREDITO in c.value for c in at.caption)
    at.text_input(key=f"cb_{codigo}_precio").input("2500").run()
    next(b for b in at.button if b.label == "Crear producto").click().run()
    assert not at.exception, at.exception
    p = at.session_state["store"].tabla(schema.PRODUCTOS)
    nuevo = p[p["codigo_barras"] == codigo]
    assert len(nuevo) == 1 and nuevo.iloc[0]["nombre"] == "Marca Ficticia Gaseosa de prueba"


def test_crear_con_codigo_sin_sugerencia_no_bloquea():
    codigo = codigos.con_control("770888888888")
    at = _vista("inventario")
    at.session_state["inv_tab"] = "Crear con código de barras"
    at.session_state[f"cb_off_{codigo}"] = openfoodfacts.Consulta(openfoodfacts.ERROR, mensaje="Sin red")
    at.run()
    at.text_input(key="cb_codigo").input(codigo).run()
    assert any("Sin red" in i.value for i in at.info)
    at.text_input(key=f"cb_{codigo}_nombre").input("Producto local").run()
    at.text_input(key=f"cb_{codigo}_precio").input("1000").run()
    next(b for b in at.button if b.label == "Crear producto").click().run()
    assert not at.exception, at.exception
    p = at.session_state["store"].tabla(schema.PRODUCTOS)
    assert (p["codigo_barras"] == codigo).sum() == 1


def test_crear_con_codigo_malo_o_de_balanza():
    at = _vista("inventario")
    at.session_state["inv_tab"] = "Crear con código de barras"
    at.run()
    at.text_input(key="cb_codigo").input("7702004003509").run()
    assert any("control" in w.value for w in at.warning)
    balanza = codigos.codigo_balanza("29", "321", 1500)
    at.text_input(key="cb_codigo").input(balanza).run()
    assert not at.exception, at.exception
    assert at.text_input(key=f"cb_{balanza}_cod").value == "00321"
    assert at.radio(key=f"cb_{balanza}_unidad").value.startswith("Por kilo")


def test_vender_codigo_de_peso_y_pesaje_manual():
    at = _vista("vender")
    sku = _con_queso(at)
    at.text_input(key="buscar_producto").input(codigos.codigo_balanza("29", "123", 1250)).run()
    assert not at.exception, at.exception
    assert at.session_state["carrito"] == [{"sku": sku, "modo": "kg", "cantidad": 1250}]
    assert any("1,25 kg" in m.value for m in at.markdown)
    # escribir el código del artículo pide el peso
    at.text_input(key="buscar_producto").input("00123").run()
    assert at.session_state["pesar_sku"] == sku
    at.number_input(key=f"gramos_{sku}").set_value(750).run()
    next(b for b in at.button if b.label == "Agregar a la cuenta").click().run()
    assert not at.exception, at.exception
    assert at.session_state["carrito"][-1] == {"sku": sku, "modo": "kg", "cantidad": 750}
    # código con precio
    at.text_input(key="buscar_producto").input(codigos.codigo_balanza("25", "123", 9000)).run()
    assert at.session_state["carrito"][-1] == {"sku": sku, "modo": "kg", "cantidad": 500, "precio_fijo": 9000}
    # código de balanza de un artículo que no existe: avisa
    at.text_input(key="buscar_producto").input(codigos.codigo_balanza("29", "999", 100)).run()
    assert any("ningún producto" in w.value for w in at.warning)


def test_vender_tarjeta_pesar_y_camara_apagada():
    at = _vista("vender")
    _con_queso(at)
    at.text_input(key="buscar_producto").input("queso de prueba").run()
    next(b for b in at.button if b.label == "Pesar").click().run()
    assert not at.exception, at.exception
    assert at.session_state.get("pesar_sku")
    next(b for b in at.button if b.label == "Cancelar").click().run()
    assert not at.session_state["pesar_sku"] if "pesar_sku" in at.session_state else True
    at.toggle(key="vender_camara").set_value(True).run()
    assert not at.exception, at.exception
