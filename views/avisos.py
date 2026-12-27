"""Avisos «Cambio guardado» en pantalla (solo interfaz; la lógica está en `core/avisos.py`).

`avisar()` deja el aviso en la cola de la sesión y `mostrar()` lo enseña. `mostrar()` se llama al final de cada
recarga del programa y de cada pantalla que se recarga sola: si la pantalla se recargó justo después de guardar,
el aviso sale en la recarga siguiente en vez de perderse.
"""
from __future__ import annotations

import streamlit as st

from core import avisos

_COLA = "_avisos_pendientes"
_CONEXION = "_estado_conexion_visto"


def avisar(texto: str | None = None) -> None:
    """«Cambio guardado» (con el detalle si se da). Sale al terminar la recarga."""
    st.session_state[_COLA] = avisos.agregar(st.session_state.get(_COLA), avisos.texto_guardado(texto))


def mostrar() -> None:
    for texto in st.session_state.pop(_COLA, None) or []:
        st.toast(texto, icon=":material/check_circle:")


def vigilar_conexion(pendiente: bool, error: str | None, en_conflicto: bool) -> None:
    """Avisa una vez cuando la conexión con la nube se cae o vuelve (el indicador lo muestra siempre)."""
    ahora = avisos.estado_conexion(pendiente, error, en_conflicto)
    aviso = avisos.aviso_de_cambio(st.session_state.get(_CONEXION), ahora)
    st.session_state[_CONEXION] = ahora
    if aviso == avisos.SE_CAYO:
        st.toast(aviso, icon=":material/cloud_off:")
    elif aviso:
        st.toast(aviso, icon=":material/cloud_done:")
