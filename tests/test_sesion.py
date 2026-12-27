"""Sesión de 12 horas que sobrevive a recargar la página: ficha firmada y atada a un negocio (`core/sesion.py`)."""
from __future__ import annotations

import json

import pytest

from core import auth, sesion

SECRETO = sesion.secreto_desde("sava-stock", "token-de-prueba")
CLAVE = "sha256:" + "a" * 64  # la clave guardada (en hash), como en los secrets o en el registro de negocios
T0 = 1_766_000_000


def _ficha(**cambios) -> sesion.Ficha:
    f = sesion.nueva("ana", CLAVE, SECRETO, T0)
    return sesion.Ficha(**{**f.__dict__, **cambios})


def _token(**cambios) -> str:
    return sesion.firmar(_ficha(**cambios), SECRETO)


def _validar(token, negocio="ana", configurada=CLAVE, ahora=T0 + 60, anuladas=None):
    return sesion.validar(token, SECRETO, anuladas or sesion.Anuladas(), negocio, configurada, ahora)


def test_la_sesion_dura_12_horas_y_se_cambia_en_un_solo_sitio():
    assert auth.SESION_HORAS == 12
    assert sesion.DURACION == 12 * 3600


def test_firmar_y_leer_devuelve_la_misma_ficha():
    f = _ficha()
    assert sesion.leer(sesion.firmar(f, SECRETO), SECRETO) == f
    assert _validar(sesion.firmar(f, SECRETO)) == (f, False)


def test_la_ficha_no_lleva_la_clave_ni_su_hash():
    token = _token()
    cuerpo = sesion._desde_b64(token.split(".")[0]).decode()
    assert CLAVE not in cuerpo and "a" * 64 not in cuerpo
    assert set(json.loads(cuerpo)) == {"negocio", "huella", "inicio", "nonce", "v"}
    assert len(token) < sesion.MAX_TOKEN


def test_la_huella_depende_del_secreto_del_servidor():
    assert sesion.huella(CLAVE, SECRETO) != sesion.huella(CLAVE, sesion.secreto_desde("otro"))


def test_ficha_editada_o_con_otro_secreto_no_sirve():
    token = _token()
    cuerpo, firma = token.split(".")
    datos = json.loads(sesion._desde_b64(cuerpo))
    datos["negocio"] = "otro-negocio"
    falsa = sesion._b64(json.dumps(datos).encode()) + "." + firma
    assert sesion.leer(falsa, SECRETO) is None
    assert sesion.leer(token, sesion.secreto_desde("otro")) is None
    assert sesion.leer(token[:-2] + ("AA" if not token.endswith("AA") else "BB"), SECRETO) is None


@pytest.mark.parametrize("basura", [None, "", "sin-punto", "a.b.c", "x" * 700 + ".y", "%%%.%%%"])
def test_basura_o_ficha_demasiado_larga_no_sirve(basura):
    assert sesion.leer(basura, SECRETO) is None
    assert _validar(basura) == (None, False)


def test_ficha_firmada_pero_con_datos_raros_no_sirve():
    cuerpo = sesion._b64(b'{"negocio": "ana"}')
    assert sesion.leer(f"{cuerpo}.{sesion._firma(cuerpo, SECRETO)}", SECRETO) is None
    otra_version = sesion.firmar(_ficha(v=99), SECRETO)
    assert sesion.leer(otra_version, SECRETO) is None


def test_la_cookie_de_un_negocio_no_abre_otro():
    token = _token()
    assert _validar(token, negocio="bea") == (None, False)
    assert _validar(token, negocio="_") == (None, False)
    assert sesion.nombre_cookie("ana") != sesion.nombre_cookie("bea") != sesion.nombre_cookie("")


def test_cambiar_la_clave_invalida_la_ficha():
    assert _validar(_token(), configurada="sha256:" + "b" * 64) == (None, False)
    assert _validar(_token(), configurada="") == (None, False)


def test_salir_anula_la_ficha_aunque_el_navegador_la_conserve():
    anuladas, f = sesion.Anuladas(), _ficha()
    token = sesion.firmar(f, SECRETO)
    anuladas.anular(f)
    assert _validar(token, anuladas=anuladas) == (None, False)
    # pasado el tiempo de vida de la ficha, la lista de anuladas se limpia sola (la ficha ya venció igual)
    assert not anuladas.anulada(f, T0 + sesion.DURACION + sesion.GRACIA + 1)


def test_vence_a_las_12_horas():
    token = _token()
    assert _validar(token, ahora=T0 + sesion.DURACION - 1)[0] is not None
    assert _validar(token, ahora=T0 + sesion.DURACION) == (None, True)
    assert _validar(token, ahora=T0 - 3600) == (None, True)  # ficha del futuro


def test_estado_aviso_gracia_y_sin_uso():
    assert sesion.estado(T0, T0, T0 + 11 * 3600) == sesion.VIGENTE
    assert sesion.estado(T0, T0 + 12 * 3600, T0 + 12 * 3600) == sesion.AVISO
    assert sesion.estado(T0, T0 + 12 * 3600, T0 + 12 * 3600 + sesion.GRACIA) == sesion.CERRADA
    assert sesion.estado(T0, T0, T0 + sesion.DURACION + 1) == sesion.CERRADA  # 12 horas sin uso
    assert sesion.estado(T0, T0, T0 - 301) == sesion.CERRADA


def test_vida_de_la_cookie():
    f = _ficha()
    assert sesion.segundos_restantes(f, T0) == 12 * 3600
    assert sesion.segundos_restantes(f, T0 + 3 * 3600) == 9 * 3600
    assert sesion.segundos_restantes(f, T0 + 13 * 3600) == 0


def test_nombre_de_la_cookie_solo_con_caracteres_seguros():
    assert sesion.nombre_cookie("ana") == "sava_sesion_ana"
    assert sesion.nombre_cookie("") == "sava_sesion__"
    assert sesion.nombre_cookie("a'b;c=d<e>/") == "sava_sesion_abcde"
    assert sesion.clave_negocio("") == "_" and sesion.clave_negocio("ana") == "ana"


def test_scripts_de_la_cookie():
    token = _token()
    guardar = sesion.script_guardar("sava_sesion_ana", token, 3600)
    assert token in guardar and "max-age=3600" in guardar and "SameSite=Lax" in guardar and "path=/" in guardar
    assert "Secure" in guardar and "location.protocol === 'https:'" in guardar
    assert CLAVE not in guardar
    borrar = sesion.script_borrar("sava_sesion_ana")
    assert "max-age=0" in borrar and token not in borrar
    assert "max-age=0" in sesion.script_guardar("sava_sesion_ana", token, -5)
