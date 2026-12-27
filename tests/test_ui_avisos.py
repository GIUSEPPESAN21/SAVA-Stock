"""«Cambio guardado»: cada guardado deja un aviso que se ve aunque la pantalla se recargue justo después."""
from __future__ import annotations

from tests.test_ui import _abrir, _vista


def _avisos(at) -> list[str]:
    vistos = [str(t.value) for t in at.toast]
    pendientes = at.session_state["_avisos_pendientes"] if "_avisos_pendientes" in at.session_state else []
    return vistos + list(pendientes)


def test_toma_de_inventario_avisa_cambio_guardado():
    at = _abrir(_vista("centro"), "Toma de inventario")
    caja = next(n for n in at.number_input if n.label == "Contado")
    caja.set_value(int(caja.value) + 1).run()
    next(b for b in at.button if b.label == "Guardar 1 ajustes").click().run()
    assert not at.exception, at.exception
    assert any(a.startswith("Cambio guardado") for a in _avisos(at)), _avisos(at)


def test_ajuste_por_conteo_avisa_cambio_guardado():
    at = _vista("inventario")
    at.session_state["inv_tab"] = "Ajuste por conteo"
    at.run()
    lista = at.selectbox(key="sel_ajuste")
    lista.select(lista.options[0]).run()
    assert not at.exception, at.exception
    contado = next(n for n in at.number_input if n.label.startswith("¿Cuánt"))
    contado.set_value(int(contado.value) + 2)
    next(t for t in at.text_input if t.label == "Motivo").input("Conteo de prueba")
    next(b for b in at.button if b.label == "Guardar ajuste").click().run()
    assert not at.exception, at.exception
    assert any(a.startswith("Cambio guardado · Ajuste guardado") for a in _avisos(at)), _avisos(at)


def test_cada_seleccion_de_producto_ofrece_la_camara():
    at = _vista("inventario")
    for pestana, clave in (("Entrada de mercancía", "sel_entrada_camara"), ("Ajuste por conteo", "sel_ajuste_camara"),
                           ("Editar producto", "sel_editar_camara")):
        at.session_state["inv_tab"] = pestana
        at.run()
        assert not at.exception, (pestana, at.exception)
        assert any(t.key == clave for t in at.toggle), pestana
