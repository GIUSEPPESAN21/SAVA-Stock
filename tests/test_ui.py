"""Pruebas de humo de la interfaz con streamlit.testing (sin navegador)."""
from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")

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


def test_login():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    assert not at.exception
    at.text_input[0].input("mala")
    at.button[0].click()
    at.run()
    assert any("incorrecta" in e.value for e in at.error)
    at.text_input[0].input("demo")
    at.button[0].click()
    at.run()
    assert not at.exception
    assert not any(t.label == "Clave" for t in at.text_input)  # ya no está el formulario de acceso


@pytest.mark.parametrize("modulo", ["inicio", "vender", "inventario", "centro", "ventas", "caja", "reportes", "ajustes"])
def test_cada_pantalla_carga(modulo):
    _vista(modulo)


def test_venta_completa_desde_la_interfaz():
    at = _vista("vender")
    # escáner: código de barras exacto agrega 1 unidad al carrito
    at.text_input(key="buscar_producto").input("2000000000015").run()
    assert not at.exception
    assert at.session_state["carrito"] == [{"sku": "ED-0001", "modo": "unidad", "cantidad": 1}]
    at.checkbox(key="edad_ok").check().run()
    cobrar = next(b for b in at.button if b.label.startswith("Cobrar"))
    cobrar.click().run()
    assert not at.exception, at.exception
    assert at.session_state["ultima_venta"]["total"] == 52000
    assert any("Venta V-" in s.value for s in at.success)


def _abrir(at: AppTest, pestana: str) -> AppTest:
    at.session_state["centro_tab"] = pestana
    at.run()
    assert not at.exception, at.exception
    return at


def test_centro_de_inventario_kardex_y_precios():
    at = _vista("centro")
    assert any("Salud del inventario" in m.label for m in at.metric)
    _abrir(at, "Kardex")
    at.selectbox(key="centro_kardex").select_index(0).run()
    assert not at.exception
    assert any(m.label == "Saldo actual" for m in at.metric)
    _abrir(at, "Precios por categoría")
    at.text_input(key="precios_pct").input("8").run()
    assert not at.exception
    assert any(m.label == "Productos que cambian" for m in at.metric)
    at.text_input(key="precios_pct").input("no es número").run()
    assert not at.exception
    assert any("porcentaje" in e.value for e in at.error)


def test_centro_pedido_al_proveedor_genera_texto():
    at = _abrir(_vista("centro"), "Pedido al proveedor")
    at.text_input(key="ped_prov").input("Distribuidora").run()
    assert not at.exception
    assert any("Hola Distribuidora," in c.value for c in at.code)


def test_salir_vuelve_al_acceso():
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    at.text_input[0].input("demo")
    at.button[0].click()
    at.run()
    salir = [b for b in at.button if b.label == "Salir"]
    assert salir
    salir[0].click()
    at.run()
    assert not at.exception
    assert any(t.label == "Clave" for t in at.text_input)


def test_toma_de_inventario_con_cajas_ajusta_el_stock():
    at = _abrir(_vista("centro"), "Toma de inventario")
    caja = next(n for n in at.number_input if n.label == "Contado")
    sku, habia = caja.key.removeprefix("toma_"), int(caja.value)
    caja.set_value(habia + 3).run()
    assert any(m.label == "Productos con diferencia" and m.value == "1" for m in at.metric)
    next(b for b in at.button if b.label == "Guardar 1 ajustes").click().run()
    assert not at.exception, at.exception
    movimientos = at.session_state["store"].tabla("movimientos")
    assert movimientos.loc[movimientos["sku"] == sku, "cantidad"].sum() == habia + 3


@pytest.mark.parametrize(("modulo", "clave"), [("inventario", "inv_tab"), ("centro", "centro_tab")])
def test_cada_pestana_abre_sin_error(modulo, clave):
    # Pestañas perezosas: cada una se arma solo al abrirla, así que hay que abrirlas todas.
    at = _vista(modulo)
    for pestana in [t.label for t in at.tabs]:
        at.session_state[clave] = pestana
        at.run()
        assert not at.exception, (pestana, at.exception)
