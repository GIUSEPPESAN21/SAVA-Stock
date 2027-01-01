"""La app con varios negocios: enlace ?n=, clave propia, un Excel por negocio y la pantalla Negocios."""
import io
from datetime import timedelta
from pathlib import Path

import pytest
import streamlit as st
from PIL import Image
from streamlit.testing.v1 import AppTest

from core import auth, schema, sesion, tenants
from core.storage import BaseNoDisponibleError
from core.timeutil import now_utc
from views import contexto

APP = str(Path(__file__).resolve().parent.parent / "app.py")


@pytest.fixture(autouse=True)
def _limpio():
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def _app(slug: str = "", **secretos) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=90)
    if slug:
        at.query_params["n"] = slug
    for k, v in secretos.items():
        at.secrets[k] = v
    at.run()
    assert not at.exception, at.exception
    return at


def _entrar(at: AppTest, clave: str) -> AppTest:
    at.text_input[0].input(clave)
    at.button[0].click()
    at.run()
    assert not at.exception, at.exception
    return at


def _crear(slug: str = "ana", **kw):
    return contexto.directorio().crear("Ana", slug, "general", "clave-de-ana-1", **kw)


def test_enlace_desconocido_no_entra_ni_filtra():
    at = _app("no-existe")
    assert any("No encontramos ese negocio" in e.value for e in at.error)
    assert not at.text_input  # sin formulario de clave


def _todo_el_texto(at: AppTest) -> str:
    # Incluye el bloque "event", donde Streamlit pone las hojas de estilo.
    return " ".join(str(getattr(e, "value", "")) + str(e.proto) for bloque in at._tree.children.values() for e in bloque)


@pytest.mark.parametrize("slug", ["ana", ""])
def test_la_portada_nunca_muestra_la_clave(slug):
    _crear()
    at = _app(slug, APP_PASSWORD="clave-de-prueba", DEMO_PUBLICA="si")
    assert at.text_input[0].label == "Clave" and "clave-de-prueba" not in _todo_el_texto(at)
    _entrar(at, "mala")
    assert any("incorrecta" in e.value for e in at.error) and "clave-de-prueba" not in _todo_el_texto(at)


def test_cinco_claves_malas_frenan_ese_navegador_y_no_a_los_demas():
    at = _app(APP_PASSWORD="clave-de-prueba", DEMO_PUBLICA="si")
    for _ in range(5):
        _entrar(at, "mala")
    assert any("espere" in e.value for e in at.error) and not at.text_input
    otro = _app(APP_PASSWORD="clave-de-prueba", DEMO_PUBLICA="si")
    _entrar(otro, "clave-de-prueba")
    assert otro.session_state["autenticado"] == "_"


def test_la_clave_del_negocio_principal_no_abre_otro_negocio():
    _crear()
    at = _app("ana", APP_PASSWORD="clave-de-prueba")
    at.session_state["autenticado"] = "_"  # sesión abierta en el negocio principal
    at.run()
    assert at.text_input  # sigue pidiendo clave en «ana»


def test_cada_negocio_escribe_en_su_propio_excel_y_nunca_en_el_principal(monkeypatch):
    secretos = {"GITHUB_TOKEN": "t", "GITHUB_REPO": "u/datos", "GITHUB_BRANCH": "main", "GITHUB_DB_PATH": ""}
    monkeypatch.setattr(contexto, "_secreto", lambda n, d="": secretos.get(n) or d)
    monkeypatch.setattr(contexto, "_store", lambda *args: args)
    assert contexto.store_de(None) == ("u/datos", "main", "SAVA_STOCK_DB.xlsx", "estanco", False)
    ana = contexto.store_de(tenants.Negocio("ana", "Ana"))
    assert ana == ("u/datos", "main", "negocios/ana", "general", True)


def test_en_memoria_cada_negocio_tiene_su_propia_base():
    principal = contexto.store_de(None)
    ana = contexto.store_de(_crear()[0])
    assert principal is not ana and not ana.tabla(schema.PRODUCTOS).empty


def test_negocios_pide_la_clave_maestra():
    at = AppTest.from_string(
        "from views import negocios\nfrom views.contexto import Ctx, obtener_ctx\nnegocios.render(obtener_ctx())",
        default_timeout=90,
    )
    at.run()
    assert any("MASTER_PASSWORD" in w.value for w in at.warning)  # sin secreto no se puede crear nada
    at.secrets["MASTER_PASSWORD"] = "maestra-2026"
    at.run()
    at.text_input[0].input("mala").run()
    at.button[0].click().run()
    assert any("incorrecta" in e.value for e in at.error)
    at.text_input[0].input("maestra-2026")
    at.button[0].click().run()
    assert at.session_state["master_ok"] is True


def test_crear_negocio_y_entrar_con_su_clave():
    at = AppTest.from_string(
        "from views import negocios\nfrom views.contexto import obtener_ctx\nnegocios.render(obtener_ctx())",
        default_timeout=90,
    )
    at.secrets["MASTER_PASSWORD"] = "maestra-2026"
    at.session_state["master_ok"] = True
    at.run()
    assert not at.exception, at.exception
    at.text_input[0].input("Perfumería Ana")
    [c for c in at.checkbox if "ejemplo" in c.label][0].check()
    [b for b in at.button if b.label == "Crear negocio"][0].click().run()
    assert not at.exception, at.exception
    nueva = at.session_state["negocio_nueva_clave"]
    assert nueva["slug"] == "perfumeria-ana"
    # el negocio nuevo ya abre con su enlace y su clave generada
    app = _app("perfumeria-ana")
    _entrar(app, nueva["clave"])
    assert app.session_state["autenticado"] == "perfumeria-ana"
    # la clave compartida de la app NO abre un negocio con clave propia
    otra = _app("perfumeria-ana", APP_PASSWORD="clave-de-prueba")
    _entrar(otra, "clave-de-prueba")
    assert any("incorrecta" in e.value for e in otra.error)


# ------------------------------------------------- color, logo, pausa y sesión
def _png(ancho: int = 900, alto: int = 300) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), "#0F766E").save(buf, "PNG")
    return buf.getvalue()


def test_color_y_logo_propios_en_la_portada():
    _crear(color="#0f766e")
    contexto.guardar_logo("ana", _png())
    texto = _todo_el_texto(_app("ana"))
    assert "--sb-primario:#0F766E" in texto and "class=\\'mc-logo" in texto
    normal = _todo_el_texto(_app(""))
    assert "--sb-primario:#8E1B3A" in normal and "class=\\'sp-logo-negocio" not in normal  # la demo


def test_negocio_en_pausa_no_deja_entrar_y_conserva_los_datos():
    negocio, _ = _crear()
    antes = len(contexto.store_de(negocio).tabla(schema.PRODUCTOS))
    contexto.directorio().activar("ana", False)
    at = _app("ana")
    assert any("en pausa" in i.value for i in at.info) and not at.text_input
    contexto.directorio().activar("ana", True)
    assert _app("ana").text_input and len(contexto.store_de(negocio).tabla(schema.PRODUCTOS)) == antes


def test_cambiar_la_clave_cierra_las_sesiones_abiertas():
    _crear()
    at = _entrar(_app("ana"), "clave-de-ana-1")
    assert at.session_state["autenticado"] == "ana"
    contexto.directorio().nueva_clave("ana", "otra-clave-22")
    at.run()
    assert [t.label for t in at.text_input] == ["Clave"]


def test_sesion_olvidada_pide_la_clave_de_nuevo():
    _crear()
    at = _entrar(_app("ana"), "clave-de-ana-1")
    at.session_state["_uso"] = int((now_utc() - timedelta(hours=13)).timestamp())
    at.run()
    assert [t.label for t in at.text_input] == ["Clave"]
    assert any("12 horas" in w.value for w in at.warning)


# ------------------------------------------------- sesión de 12 horas que sobrevive a recargar
def _espiar_fichas(monkeypatch) -> list[str]:
    """Guarda las fichas firmadas que la app manda al navegador (como si fueran la cookie)."""
    fichas: list[str] = []
    firmar = sesion.firmar

    def espia(ficha, secreto):
        fichas.append(firmar(ficha, secreto))
        return fichas[-1]

    monkeypatch.setattr(sesion, "firmar", espia)
    return fichas


def _navegador_con(monkeypatch, cookies: dict[str, str]) -> None:
    monkeypatch.setattr(contexto, "_token_del_navegador", lambda slug: cookies.get(sesion.nombre_cookie(slug)))


def test_la_sesion_dura_12_horas_y_la_portada_lo_dice():
    assert auth.SESION_HORAS == 12 and sesion.DURACION == 12 * 3600
    at = _app("")
    assert any("12 horas" in c.value for c in at.caption)
    assert "10 horas" not in _todo_el_texto(at)


def test_entrar_guarda_la_ficha_en_una_cookie_sin_la_clave(monkeypatch):
    _crear()
    fichas = _espiar_fichas(monkeypatch)
    at = _entrar(_app("ana"), "clave-de-ana-1")
    assert at.session_state["autenticado"] == "ana" and len(fichas) == 1
    texto = _todo_el_texto(at)
    assert "sava_sesion_ana" in texto and "SameSite=Lax" in texto and "clave-de-ana-1" not in texto
    assert "clave-de-ana-1" not in fichas[0]


def test_recargar_la_pagina_sigue_adentro_sin_pedir_la_clave(monkeypatch):
    _crear()
    fichas = _espiar_fichas(monkeypatch)
    _entrar(_app("ana"), "clave-de-ana-1")
    _navegador_con(monkeypatch, {"sava_sesion_ana": fichas[0]})
    recargada = _app("ana")  # pestaña nueva: misma cookie, sesión nueva de Streamlit
    assert recargada.session_state["autenticado"] == "ana" and "Clave" not in [t.label for t in recargada.text_input]


def test_la_cookie_de_un_negocio_no_abre_otro(monkeypatch):
    _crear()
    fichas = _espiar_fichas(monkeypatch)
    _entrar(_app("ana"), "clave-de-ana-1")
    monkeypatch.setattr(contexto, "_token_del_navegador", lambda slug: fichas[0])  # la misma ficha en cualquier lado
    principal = _app("")
    assert [t.label for t in principal.text_input] == ["Clave"]


def test_salir_anula_la_ficha_y_borra_la_cookie(monkeypatch):
    _crear()
    fichas = _espiar_fichas(monkeypatch)
    at = _entrar(_app("ana"), "clave-de-ana-1")
    _navegador_con(monkeypatch, {"sava_sesion_ana": fichas[0]})
    next(b for b in at.sidebar.button if b.label == "Salir").click()
    at.run()
    assert not at.exception, at.exception
    assert [t.label for t in at.text_input] == ["Clave"] and "max-age=0" in _todo_el_texto(at)
    assert [t.label for t in _app("ana").text_input] == ["Clave"]  # la ficha copiada ya no sirve


def test_cambiar_la_clave_invalida_la_cookie(monkeypatch):
    _crear()
    fichas = _espiar_fichas(monkeypatch)
    _entrar(_app("ana"), "clave-de-ana-1")
    contexto.directorio().nueva_clave("ana", "otra-clave-22")
    _navegador_con(monkeypatch, {"sava_sesion_ana": fichas[0]})
    assert [t.label for t in _app("ana").text_input] == ["Clave"]


def test_a_las_12_horas_avisa_y_a_las_12_y_media_cierra():
    _crear()
    at = _entrar(_app("ana"), "clave-de-ana-1")
    ahora = int(now_utc().timestamp())
    at.session_state["_inicio"] = ahora - 12 * 3600 - 60
    at.run()
    assert not at.exception, at.exception
    assert any("12 horas" in w.value for w in at.warning) and at.session_state["autenticado"] == "ana"
    at.session_state["_inicio"] = ahora - 13 * 3600
    at.run()
    assert [t.label for t in at.text_input] == ["Clave"] and any("12 horas" in w.value for w in at.warning)


def test_si_la_nube_falla_lo_dice_y_no_abre_una_base_vacia(monkeypatch):
    def caida(*_):
        raise BaseNoDisponibleError("GitHub respondió 500")

    monkeypatch.setattr(contexto, "store_de", caida)
    at = _app("", APP_PASSWORD="clave-de-prueba")
    assert any("No se pudo abrir la base" in e.value for e in at.error) and not at.text_input


def test_con_ventas_reales_no_se_puede_cargar_la_demo_ni_borrar_con_una_casilla():
    guion = """
import streamlit as st
from core import config, demo, schema
from core.storage import MemoryBackend, Store
from views import ajustes
from views.contexto import Ctx
if "store" not in st.session_state:
    s = Store(MemoryBackend())
    demo.cargar_demo(s)
    with s.transaction("ya es real") as tx:
        c = tx.tabla(schema.CONFIG)
        tx.reemplazar(schema.CONFIG, c[c["clave"] != "demo.activo"])
    st.session_state["store"] = s
s = st.session_state["store"]
ajustes.render(Ctx(store=s, cfg=config.leer(s), en_la_nube=False))
"""
    at = AppTest.from_string(guion, default_timeout=90).run()
    assert not at.exception, at.exception
    assert not any("demostración" in b.label for b in at.button)
    borrar = lambda: next(b for b in at.button if b.label == "Empezar con datos reales")  # noqa: E731
    at.checkbox(key="ok_real").check().run()
    assert borrar().disabled
    at.text_input(key="ok_nombre").input("Demo SAVA Stock").run()
    assert not borrar().disabled


def test_ninguna_pantalla_usa_tablas_tipo_excel():
    raiz = Path(APP).parent
    for archivo in [raiz / "app.py", *(raiz / "views").glob("*.py")]:
        codigo = archivo.read_text(encoding="utf-8")
        for pieza in ("st.dataframe(", "st.data_editor(", "st.table("):
            assert pieza not in codigo, f"{archivo.name} usa {pieza}"


def test_clave_maestra_abre_y_la_portada_no_la_menciona():
    at = _app(APP_PASSWORD="clave-de-prueba", MASTER_PASSWORD="maestra-inventada-7")
    texto = _todo_el_texto(at).lower()
    assert "maestra" not in texto
    _entrar(at, "maestra-inventada-8")
    assert any("incorrecta" in e.value for e in at.error)
    _entrar(at, "maestra-inventada-7")
    assert at.session_state["autenticado"] == "_"
    at.secrets["MASTER_PASSWORD"] = "maestra-cambiada-9"  # cambiarla cierra las sesiones abiertas
    at.run()
    assert "autenticado" not in at.session_state


def test_sin_clave_maestra_solo_abre_la_del_negocio():
    at = _entrar(_app(APP_PASSWORD="clave-de-prueba"), "maestra-inventada-7")
    assert any("incorrecta" in e.value for e in at.error)
    _entrar(at, "clave-de-prueba")
    assert at.session_state["autenticado"] == "_"


def test_el_freno_de_la_maestra_es_uno_para_todos_los_enlaces_y_el_negocio_sigue_entrando():
    from views.contexto import freno_maestra

    at = _app(APP_PASSWORD="clave-de-prueba", MASTER_PASSWORD="maestra-inventada-7")
    _entrar(at, "mala")
    for _ in range(29):  # los demás fallos llegan de otros enlaces o de ?admin=1
        freno_maestra().fallo()
    _entrar(at, "maestra-inventada-7")
    assert "autenticado" not in at.session_state
    admin = AppTest.from_string(
        "from views import negocios\nfrom views.contexto import obtener_ctx\nnegocios.render(obtener_ctx())",
        default_timeout=90,
    )
    admin.secrets["MASTER_PASSWORD"] = "maestra-inventada-7"
    admin.run()
    assert any("Demasiados intentos" in e.value for e in admin.error)
    assert not admin.text_input
    _entrar(at, "clave-de-prueba")
    assert at.session_state["autenticado"] == "_"


def test_fallar_en_negocios_tambien_gasta_el_freno(monkeypatch):
    from core import maestra

    fallos = []
    monkeypatch.setattr(maestra.Freno, "fallo", lambda self: fallos.append(1))
    at = AppTest.from_string(
        "from views import negocios\nfrom views.contexto import obtener_ctx\nnegocios.render(obtener_ctx())",
        default_timeout=90,
    )
    at.secrets["MASTER_PASSWORD"] = "maestra-inventada-7"
    at.run()
    at.text_input[0].input("mala")
    at.button[0].click().run()
    assert fallos == [1]


def test_cada_ingreso_de_soporte_queda_anotado_y_un_fallo_al_anotar_no_impide_entrar(monkeypatch):
    from core import config
    from views import contexto

    anotados = []
    monkeypatch.setattr(contexto.cfg_mod, "anotar_soporte", lambda store, cuando: anotados.append(cuando))
    _entrar(_app(APP_PASSWORD="clave-de-prueba", MASTER_PASSWORD="maestra-inventada-7"), "clave-de-prueba")
    assert anotados == []  # el ingreso del negocio no se anota como soporte
    _entrar(_app(APP_PASSWORD="clave-de-prueba", MASTER_PASSWORD="maestra-inventada-7"), "maestra-inventada-7")
    assert len(anotados) == 1

    def falla(store, cuando):
        raise RuntimeError("sin nube")

    monkeypatch.setattr(config, "anotar_soporte", falla)
    at = _entrar(_app(APP_PASSWORD="clave-de-prueba", MASTER_PASSWORD="maestra-inventada-7"), "maestra-inventada-7")
    assert at.session_state["autenticado"] == "_"


def test_el_rastro_de_soporte_llega_a_la_base_de_un_negocio_guardado_por_mes():
    from core import config
    from core.particionado import ArchivosMemoria, BackendParticionado
    from core.storage import Store

    archivos = ArchivosMemoria()
    store = Store(BackendParticionado(archivos, "negocios/uno"))
    store.cargar()
    for cuando in ("2027-01-01T10:00:00+00:00", "2027-01-02T10:00:00+00:00"):
        config.anotar_soporte(store, cuando)
        assert store.esperar_guardado()
        otra = Store(BackendParticionado(archivos, "negocios/uno"))
        otra.cargar()
        assert config.leer(otra)[config.SOPORTE] == cuando
