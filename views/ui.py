"""Piezas visuales compartidas (solo interfaz, sin lógica de negocio).

Todo es HTML/CSS estático y liviano: no agrega cálculos ni recargas.
Solo se usan selectores `data-testid` estables de Streamlit.
"""
from __future__ import annotations

import base64
from functools import cache
from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from core import sava
from views import marca

PRIMARIO = "#8E1B3A"
ACENTO = "#E8B04B"
OSCURO = "#1C1417"
SUAVE = "#FBF1F3"

# Contenido centrado con ancho máximo cómodo de leer, y un poco menos de
# espacio vacío arriba. Botones y campos un poco más altos para tocar fácil.
CSS = f"""
<style>
[data-testid='stMainBlockContainer'] {{
  max-width: 1240px; margin: 0 auto; padding-top: 1.6rem; padding-bottom: 3rem;
}}
/* Sin íconos de Streamlit arriba a la derecha (menú, compartir, GitHub, estrella, desplegar).
   No se oculta stHeader completo: ahí vive el botón para volver a abrir la barra lateral. */
[data-testid='stToolbarActions'], [data-testid='stToolbarActionButton'], [data-testid='stMainMenu'],
[data-testid='stAppDeployButton'], [data-testid='stDecoration'] {{ display: none !important; }}
[data-testid='stHeader'] {{ background: transparent; }}
[data-testid='stMetric'] {{ background: #FFFFFF; }}
[data-testid='stMetricLabel'] p {{ font-size: 1rem; color: #4A4A4A; }}
[data-testid='stBaseButton-primary'], [data-testid='stBaseButton-secondary'] {{ min-height: 2.9rem; }}
[data-testid='stTextInputRootElement'] input {{ font-size: 1.05rem; }}
[data-testid='stSidebarNav'] a span {{ font-size: 1.05rem; }}
/* Tarjetas de Vender: rejilla que llena la fila (2 por fila en portátil, 3 en monitor grande). */
[data-testid='stLayoutWrapper']:has(> [class*='st-key-tarjeta_']) {{
  flex: 1 1 210px !important; min-width: 210px; max-width: 360px;
}}
.ed-cabecera {{
  background: {OSCURO}; color: #F8E3C4; border-radius: 16px; padding: 1.1rem 1.5rem;
  margin: 0 0 1.2rem 0; display: flex; align-items: center; justify-content: space-between; gap: 1rem;
  border-bottom: 4px solid {ACENTO};
}}
.ed-cabecera h1 {{ color: #FFFFFF; font-size: 2rem; margin: 0; padding: 0; line-height: 1.15; }}
.ed-cabecera .ed-sub {{ color: {ACENTO}; font-size: 1rem; margin-top: .25rem; }}
.ed-cabecera .ed-chip {{
  border: 1px solid {ACENTO}; color: {ACENTO}; border-radius: 999px; padding: .3rem .9rem;
  font-size: .95rem; white-space: nowrap;
}}
</style>
"""


def estilos() -> None:
    st.html(CSS + marca.CSS)


def encabezado(titulo: str, subtitulo: str = "", etiqueta: str = "") -> None:
    """Franja oscura con borde oro: título de la pantalla, subtítulo y una etiqueta opcional."""
    sub = f"<div class='ed-sub'>{escape(subtitulo)}</div>" if subtitulo else ""
    chip = f"<div class='ed-chip'>{escape(etiqueta)}</div>" if etiqueta else ""
    st.html(f"<div class='ed-cabecera'><div><h1>{escape(titulo)}</h1>{sub}</div>{chip}</div>")


SAVA = {
    "lema": sava.LEMA,
    "zona": "Buga · Tuluá · Cali",
    "whatsapp": "573222074527",
    "whatsapp_txt": "322 207 4527",
    "instagram": "savasoftware",
    "web": "https://savasoftware.streamlit.app",
}
_RAIZ = Path(__file__).resolve().parent.parent / "assets"


@cache
def _logo_blanco() -> str:
    """Logo blanco de SAVA como data URI, para usarlo dentro de HTML."""
    return "data:image/png;base64," + base64.b64encode((_RAIZ / "sava-claro.png").read_bytes()).decode("ascii")


def sello_sava(fondo_oscuro: bool = True) -> None:
    """Tarjeta de SAVA (logo, nombre, lema, enlace, WhatsApp e Instagram) para la barra lateral y Ajustes.

    `fondo_oscuro` se deja por compatibilidad: la tarjeta trae su propio fondo oscuro de marca.
    """
    st.html(marca.bloque_html(_logo_blanco(), lateral=fondo_oscuro))


def enlace_whatsapp(mensaje: str = "") -> str:
    """Enlace directo al WhatsApp de SAVA con el mensaje ya escrito."""
    texto = " ".join(str(mensaje).split())
    return f"https://wa.me/{SAVA['whatsapp']}" + (f"?text={quote(texto)}" if texto else "")
