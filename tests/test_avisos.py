from core import avisos


def test_texto_guardado_siempre_dice_cambio_guardado():
    assert avisos.texto_guardado() == "Cambio guardado"
    assert avisos.texto_guardado("") == "Cambio guardado"
    assert avisos.texto_guardado("cambio guardado.") == "Cambio guardado"
    assert avisos.texto_guardado("Venta   registrada\n") == "Cambio guardado · Venta registrada"


def test_texto_guardado_es_corto():
    assert len(avisos.texto_guardado("x" * 500)) == 120


def test_cola_no_repite_y_guarda_los_ultimos():
    cola = avisos.agregar(None, "a")
    cola = avisos.agregar(cola, "b")
    cola = avisos.agregar(cola, "a")
    assert cola == ["b", "a"]
    for t in "cdef":
        cola = avisos.agregar(cola, t)
    assert cola == ["d", "e", "f"]


def test_cola_ignora_texto_vacio_y_no_cambia_la_original():
    original = ["a"]
    assert avisos.agregar(original, "  ") == ["a"]
    avisos.agregar(original, "b")
    assert original == ["a"]


def test_estado_de_la_conexion():
    assert avisos.estado_conexion(False, None, False) == avisos.OK
    assert avisos.estado_conexion(True, None, False) == avisos.PENDIENTE
    assert avisos.estado_conexion(True, "sin red", False) == avisos.SIN_CONEXION
    assert avisos.estado_conexion(True, "sin red", True) == avisos.CONFLICTO


def test_aviso_solo_cuando_la_conexion_cambia():
    assert avisos.aviso_de_cambio(None, avisos.SIN_CONEXION) is None  # primera mirada: el indicador ya lo dice
    assert avisos.aviso_de_cambio(avisos.OK, avisos.OK) is None
    assert avisos.aviso_de_cambio(avisos.PENDIENTE, avisos.SIN_CONEXION) == avisos.SE_CAYO
    assert avisos.aviso_de_cambio(avisos.SIN_CONEXION, avisos.PENDIENTE) is None  # aún subiendo
    assert avisos.aviso_de_cambio(avisos.SIN_CONEXION, avisos.OK) == avisos.VOLVIO
    assert avisos.aviso_de_cambio(avisos.OK, avisos.CONFLICTO) is None


def test_el_aviso_con_detalle_reemplaza_al_generico():
    cola = avisos.agregar(None, avisos.texto_guardado())
    cola = avisos.agregar(cola, avisos.texto_guardado("Toma de inventario guardada"))
    assert cola == ["Cambio guardado · Toma de inventario guardada"]
