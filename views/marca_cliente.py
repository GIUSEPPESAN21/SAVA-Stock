"""Marca del cliente en su propio programa (solo interfaz; el mismo archivo en Basic y Stock).

Pedido de Joseph: en el programa de un cliente, la entrada, el menú y los encabezados llevan el nombre, el logo y los
colores del negocio, y SAVA aparece solo en la tarjeta del pie. Las demos de SAVA y la app sin `?n=` conservan la
presentación de SAVA.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from html import escape

import streamlit as st

from core import config
from core.tenants import Negocio

_CLAVE = "_marca_cliente"

CSS = """<style>
.mc-logo { display: inline-flex; align-items: center; justify-content: center; background: #FFFFFF; border-radius: 18px;
  padding: .7rem .9rem; align-self: flex-start; box-shadow: 0 6px 18px rgba(15,23,42,.18); }
.mc-logo img, .sp-hero .mc-logo img { display: block; height: auto; width: auto; max-height: 120px; max-width: 240px; }
.mc-iniciales { display: inline-flex; align-items: center; justify-content: center; align-self: flex-start; width: 92px;
  height: 92px; border-radius: 24px; background: #FFFFFF; color: var(--sb-oscuro); font-size: 2.2rem; font-weight: 800; }
[data-testid="stSidebarHeader"] { height: auto; padding-top: 1.1rem; }
img[data-testid="stSidebarLogo"] { height: auto; max-height: 92px; max-width: 190px; background: #FFFFFF; border-radius: 14px;
  padding: .45rem .6rem; }
img[data-testid="stHeaderLogo"] { background: #FFFFFF; border-radius: 8px; padding: .15rem .3rem; }
.mc-menu b { display: block; color: #FFFFFF; font-size: 1.1rem; line-height: 1.25; }
.mc-menu span.mc-ciudad { display: block; color: var(--sb-sobre-oscuro); font-size: .88rem; }
.sb-cabecera .mc-logo { padding: .3rem .45rem; border-radius: 12px; box-shadow: none; align-self: center; }
.sb-cabecera .mc-logo img { height: auto; max-height: 46px; max-width: 120px; opacity: 1; }
</style>"""


@dataclass(frozen=True)
class Marca:
    nombre: str
    logo: str = ""  # data URI; vacío = se usan las iniciales


def iniciales(nombre: str) -> str:
    palabras = [p for p in nombre.split() if p[:1].isalnum()]
    principales = [p for p in palabras if len(p) > 2] or palabras
    return "".join(p[0] for p in principales[:2]).upper() or "•"


def fijar(negocio: Negocio | None, nombre: str, logo: str = "") -> Marca | None:
    """Deja lista la marca de esta recarga. Devuelve None en la app de SAVA y en sus demos."""
    marca = Marca(nombre, logo) if negocio is not None and not negocio.es_demo else None
    st.session_state[_CLAVE] = marca
    if marca:
        st.html(CSS)
        st.set_page_config(page_title=f"{nombre} · Inventario y ventas", page_icon=":material/storefront:", layout="wide")
    return marca


def actual() -> Marca | None:
    return st.session_state.get(_CLAVE)


def insignia(marca: Marca) -> str:
    """Logo del negocio sobre blanco o, si no tiene, sus iniciales."""
    if marca.logo:
        return f"<div class='mc-logo'><img src='{escape(marca.logo)}' alt='{escape(marca.nombre)}'></div>"
    return f"<div class='mc-iniciales' aria-hidden='true'>{escape(iniciales(marca.nombre))}</div>"


def logo_menu(marca: Marca, color: str) -> str:
    """Imagen para `st.logo`: el logo del negocio o un cuadro con sus iniciales."""
    if marca.logo:
        return marca.logo
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' width='72' height='72' viewBox='0 0 72 72'><text x='36' y='48' "
        f"text-anchor='middle' font-family='Arial, sans-serif' font-size='34' font-weight='700' fill='{escape(color)}'>"
        f"{escape(iniciales(marca.nombre))}</text></svg>"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def nombre_visible(negocio: Negocio | None, guardado: str, datos_de_ejemplo: bool) -> str:
    """Nombre escrito en Ajustes. Si sigue el de fábrica o el de los datos de ejemplo, vale el del registro."""
    de_fabrica = guardado in ("", "Mi negocio", config.DEFAULTS["negocio.nombre"]) or (
        datos_de_ejemplo and "demo" in guardado.lower())
    if negocio is not None and not negocio.es_demo and de_fabrica:
        return negocio.nombre
    return guardado or (negocio.nombre if negocio else "Mi negocio")


def hero_html(marca: Marca) -> str:
    """Panel de la entrada: solo el negocio, con sus colores."""
    return (
        f"<div class='sp-hero'>{insignia(marca)}"
        f"<h1 style='margin-top:1.3rem'>{escape(marca.nombre)}<br><span>Inventario y ventas</span></h1>"
        "<p>Todo su negocio en un solo lugar.</p>"
        "<ul><li>Registre sus ventas</li><li>Vea qué hay y qué se está acabando</li>"
        "<li>Cuadre la caja del día</li></ul></div>"
    )


def menu_html(marca: Marca, ciudad: str = "") -> str:
    """Nombre y ciudad del negocio en el menú lateral (el logo va arriba, con `logo_menu`)."""
    lugar = f"<span class='mc-ciudad'>{escape(ciudad)}</span>" if ciudad else ""
    return f"<div class='mc-menu'><b>{escape(marca.nombre)}</b>{lugar}</div>"
