"""Demo de SAVA Stock (negocio ficticio «Demo SAVA Stock»). Solo enrutado, sesión y acceso."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import streamlit as st

from core import auth
from core.timeutil import hora_colombiana, now_utc
from views import ajustes, caja, centro, inicio, inventario, portada, reportes, sava_info, vender, ventas
from views.contexto import es_demo_publica, estado_guardado, hay_nube, obtener_ctx, salir, secreto
from views.ui import enlace_whatsapp, estilos, sello_sava

st.set_page_config(page_title="Demo SAVA Stock · SAVA Software", page_icon=":material/liquor:", layout="wide")
estilos()

_LOGO_SAVA = Path(__file__).resolve().parent / "assets" / "sava-claro.png"


@st.cache_resource(show_spinner=False)
def _cerrojo() -> auth.Cerrojo:
    """Un solo contador para toda la app: recargar la página o abrir otra pestaña no lo reinicia."""
    return auth.Cerrojo()


def _pantalla_bloqueo(hasta: datetime) -> None:
    st.error(f"Por seguridad, el acceso quedó bloqueado {auth.BLOQUEO_MINUTOS} minutos tras "
             f"{auth.MAX_INTENTOS} claves incorrectas. Podrá intentarlo de nuevo a las "
             f"**{hora_colombiana(hasta).split(' ', 1)[1]}**.", icon=":material/lock:")
    st.stop()


def _login(nombre: str) -> None:
    with portada.portada(_LOGO_SAVA, nombre):
        configurada = secreto("APP_PASSWORD")
        if not configurada and not hay_nube():
            configurada = "demo"
            st.info("Modo demostración sin base en la nube. Clave: **demo**", icon=":material/science:")
        elif es_demo_publica() and configurada:
            st.info(f"**Demo pública de SAVA Stock.** Clave: **{configurada}**  \nPruebe vender, revisar el "
                    "inventario y ver los reportes. El negocio y los datos son ficticios.", icon=":material/science:")
        else:
            st.caption("Ingrese la clave del negocio para entrar.")
        if not configurada:
            st.error("Falta APP_PASSWORD en los secrets de Streamlit. Ver DEPLOY.md.")
            st.link_button("Pedir ayuda a SAVA por WhatsApp", enlace_whatsapp("Hola SAVA, la demo de SAVA Stock no abre."),
                           icon=":material/support_agent:")
            st.stop()
        # Sin bloqueo en la demo pública: la clave está a la vista y un bloqueo solo dejaría a todos por fuera.
        cerrojo = None if es_demo_publica() else _cerrojo()
        hasta = cerrojo.bloqueado_hasta(now_utc()) if cerrojo else None
        if hasta is not None:
            _pantalla_bloqueo(hasta)
        with st.form("login"):
            clave = st.text_input("Clave", type="password")
            if st.form_submit_button("Entrar", type="primary", width="stretch"):
                if cerrojo and cerrojo.bloqueado_hasta(now_utc()) is not None:
                    st.rerun()  # otra pestaña activó el bloqueo mientras este formulario estaba abierto
                if auth.clave_valida(clave, configurada):
                    if cerrojo:
                        cerrojo.registrar_exito()
                    st.session_state["autenticado"] = True
                    st.rerun()
                if cerrojo and cerrojo.registrar_fallo(now_utc()) is not None:
                    st.rerun()
                st.error("Clave incorrecta.")


def main() -> None:
    ctx = obtener_ctx()
    nombre = ctx.cfg.get("negocio.nombre", "Demo SAVA Stock")
    if not st.session_state.get("autenticado"):
        _login(nombre)
        return

    st.logo("assets/logo.svg", size="large", icon_image="assets/icono.svg")
    with st.sidebar:
        st.caption(f"{nombre} · {ctx.cfg.get('negocio.ciudad', '')}")
        st.badge("Plan SAVA Stock", icon=":material/workspace_premium:", color="orange")
        if ctx.es_demo:
            st.warning("Datos de demostración", icon=":material/science:")
        if ctx.demo_publica:
            st.link_button("Quiero SAVA Stock para mi negocio",
                           enlace_whatsapp("Hola SAVA, vi la demo de SAVA Stock y quiero cotizarlo para mi negocio. "
                                           "Mi negocio y ciudad: "),
                           icon=":material/storefront:", type="primary", width="stretch")
        if not ctx.en_la_nube:
            st.caption("Sin base en la nube: los cambios se pierden al reiniciar.")
        estado_guardado(ctx)

    paginas = {
        "Día a día": [
            st.Page(lambda: inicio.render(ctx), title="Hoy", icon=":material/today:", url_path="hoy", default=True),
            st.Page(lambda: vender.render(ctx), title="Vender", icon=":material/point_of_sale:", url_path="vender"),
            st.Page(lambda: ventas.render(ctx), title="Ventas", icon=":material/receipt_long:", url_path="ventas"),
            st.Page(lambda: caja.render(ctx), title="Cuadre de caja", icon=":material/payments:", url_path="caja"),
        ],
        "Inventario profesional": [
            st.Page(lambda: inventario.render(ctx), title="Inventario", icon=":material/inventory_2:",
                    url_path="inventario"),
            st.Page(lambda: centro.render(ctx), title="Centro de inventario", icon=":material/monitor_heart:",
                    url_path="centro"),
            st.Page(lambda: reportes.render(ctx), title="Reportes e IA", icon=":material/insights:", url_path="reportes"),
        ],
        "Programa": [
            st.Page(lambda: ajustes.render(ctx), title="Ajustes", icon=":material/settings:", url_path="ajustes"),
            st.Page(lambda: sava_info.render(nombre, _LOGO_SAVA, acento="#8E1B3A"), title="Conozca SAVA",
                    icon=":material/rocket_launch:", url_path="sava"),
        ],
    }
    nav = st.navigation(paginas)
    with st.sidebar:
        st.divider()
        if st.button("Salir", icon=":material/logout:", width="stretch"):
            salir(ctx)
        sello_sava(fondo_oscuro=True)
    try:
        nav.run()
    except Exception as exc:  # noqa: BLE001 - cualquier falla inesperada: mensaje amable y soporte directo
        st.error("Algo salió mal en esta pantalla. Sus datos están a salvo. Avísenos y lo revisamos.",
                 icon=":material/error:")
        st.link_button("Reportar la falla a SAVA por WhatsApp",
                       enlace_whatsapp(f"Hola SAVA, falla en SAVA Stock ({nombre}). Pantalla: {nav.title}. "
                                       f"Detalle: {type(exc).__name__}: {str(exc)[:300]}"),
                       icon=":material/support_agent:")


main()
