"""Escáner de códigos de barras con la cámara (solo interfaz).

Tres caminos, del más cómodo al que siempre funciona:
1. Cámara en vivo: componente propio (`views/escaner_web/`) que decodifica en el celular con
   @zxing/library (Apache-2.0) o con el lector nativo del navegador. Solo llega el texto del código.
2. Foto del código (`st.camera_input`): si la cámara en vivo no abre; la foto se lee en el servidor con
   zxing-cpp y se descarta.
3. Escribir el código (cada pantalla tiene su campo).
"""
from __future__ import annotations

from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from core import foto_codigo, openfoodfacts
from core.paleta import Paleta

_CARPETA = Path(__file__).resolve().parent / "escaner_web"
_componente = components.declare_component("escaner_sava", path=str(_CARPETA))


def _nuevo(clave: str, lectura: str) -> bool:
    """True solo la primera vez que llega una lectura (el componente repite su valor en cada recarga)."""
    marca = f"_escaner_visto_{clave}"
    if not lectura or st.session_state.get(marca) == lectura:
        return False
    st.session_state[marca] = lectura
    return True


def escaner(clave: str, paleta: Paleta, foto: bool = True, texto_boton: str = "") -> str:
    """Muestra el escáner y devuelve un código NUEVO una sola vez ("" si no hay lectura nueva)."""
    valor = _componente(paleta=paleta.css(), texto_boton=texto_boton, key=f"cam_{clave}", default=None)
    if isinstance(valor, dict):
        codigo, lectura = str(valor.get("codigo") or "")[:40], str(valor.get("lectura") or "")[:80]
        if codigo and _nuevo(clave, lectura):
            return codigo
    if foto and foto_codigo.disponible():
        with st.expander("¿La cámara en vivo no abre? Tome una foto del código", icon=":material/photo_camera:"):
            st.caption("La foto solo se usa para leer el código y se descarta: no se guarda.")
            imagen = st.camera_input("Foto del código de barras", key=f"foto_{clave}", label_visibility="collapsed")
            if imagen is not None and _nuevo(f"foto_{clave}", str(imagen.file_id)):
                leidos = foto_codigo.leer_foto(imagen.getvalue())
                if leidos:
                    return leidos[0]
                st.warning("No vi ningún código en la foto. Acérquese, con buena luz y el código derecho.")
    return ""


@st.cache_resource(show_spinner=False)
def cliente_off(user_agent: str) -> openfoodfacts.Cliente:
    """Un solo cliente por servidor: memoria por código y límite de 15 consultas/min compartidos (es por IP)."""
    return openfoodfacts.Cliente(openfoodfacts.obtener_con_requests(), user_agent=user_agent)
