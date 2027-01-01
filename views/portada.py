"""Portada de acceso de SAVA: la misma en Basic, Stock y Licencia (solo interfaz).

Por fuera, todos los programas de SAVA se presentan igual: letra Inter, centrada y simétrica, con lo que trae
el plan. Los colores son las variables `--sb-*` del negocio (azul de SAVA si no tiene marca propia) y, si el
negocio tiene logo, aparece encima de su nombre.
CSS con clases propias `.sp-*`, contenedores con `key` (`.st-key-sp_*`) y `data-testid` estables.
"""
from __future__ import annotations

import base64
from collections.abc import Iterator
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

from core import sava
from views import marca, marca_cliente

_TINTA = "var(--sb-tinta)"
_AZUL = "var(--sb-primario)"
_AZUL_OSCURO = "var(--sb-oscuro)"
_AZUL_SUAVE = "var(--sb-suave)"
_AZUL_CLARO = "var(--sb-claro)"
_GRIS = "var(--sb-gris)"
_LINEA = "var(--sb-linea)"
_FUENTES = "app/static/fonts"

_CSS = f"""<style>
@font-face {{ font-family: 'SAVA Inter'; src: url('{_FUENTES}/inter-400.woff2') format('woff2'); font-weight: 400; }}
@font-face {{ font-family: 'SAVA Inter'; src: url('{_FUENTES}/inter-600.woff2') format('woff2'); font-weight: 600; }}
@font-face {{ font-family: 'SAVA Inter'; src: url('{_FUENTES}/inter-700.woff2') format('woff2'); font-weight: 700 900; }}
[data-testid='stApp'], [data-testid='stMain'] {{ background: var(--sb-fondo) !important; }}
[data-testid='stHeader'] {{ background: transparent !important; }}
.st-key-sp_portada {{ max-width: 1120px; margin: 3.5vh auto 0 auto; }}
.st-key-sp_portada, .st-key-sp_portada p, .st-key-sp_portada label, .st-key-sp_portada input,
.st-key-sp_portada button, .st-key-sp_portada h3 {{ font-family: 'SAVA Inter', Inter, system-ui, sans-serif !important; }}
.sp-hero {{
  background: radial-gradient(620px 420px at 100% 0, var(--sb-primario), transparent 70%),
    linear-gradient(160deg, {_TINTA}, var(--sb-medio)); color: #FFFFFF;
  border-radius: 24px; padding: 2rem 2.2rem; box-shadow: 0 16px 40px rgba(15,23,42,.22);
  min-height: 690px; display: flex; flex-direction: column; justify-content: center;
}}
.sp-hero img {{ height: 64px; width: auto; align-self: flex-start; }}
.sp-plan {{ display: inline-block; margin-top: 1.2rem; align-self: flex-start; background: rgba(255,255,255,.12);
  border: 1px solid rgba(255,255,255,.28); color: var(--sb-sobre-oscuro); border-radius: 999px; padding: .25rem .85rem;
  font-size: .8rem; font-weight: 700; letter-spacing: .06em; text-transform: uppercase; }}
.sp-hero h1 {{ color: #FFFFFF; font-size: 2.05rem; line-height: 1.1; margin: .7rem 0 .45rem 0; font-weight: 800;
  letter-spacing: -.01em; padding: 0; }}
.sp-hero h1 span {{ color: {_AZUL_SUAVE}; display: inline-block; margin-top: .35rem; font-size: 1.3rem; line-height: 1.25;
  font-weight: 700; text-wrap: balance; }}
.sp-hero p {{ color: var(--sb-sobre-oscuro); font-size: 1.04rem; margin: .2rem 0 0 0; }}
.sp-hero ul {{ color: #FFFFFF; margin: 1rem 0 0 0; padding: 0; list-style: none; }}
.sp-hero li {{ margin: .38rem 0; padding-left: 1.7rem; position: relative; }}
.sp-hero li::before {{ content: '✓'; position: absolute; left: 0; top: 0; width: 1.2rem; height: 1.2rem;
  border-radius: 50%; background: rgba(255,255,255,.16); color: {_AZUL_SUAVE}; font-size: .78rem; font-weight: 800;
  display: flex; align-items: center; justify-content: center; margin-top: .15rem; }}
.sp-nivel {{ margin-top: 1.3rem; }}
.sp-nivel .sp-barra {{ height: 9px; border-radius: 999px; background: rgba(255,255,255,.16); overflow: hidden; }}
.sp-nivel .sp-barra span {{ display: block; height: 100%; border-radius: 999px;
  background: linear-gradient(90deg, {_AZUL_SUAVE}, #FFFFFF); }}
.sp-nivel small {{ display: block; color: var(--sb-sobre-oscuro); font-size: .85rem; margin-top: .35rem; }}
.sp-firma {{ margin-top: 1.1rem; color: var(--sb-sobre-oscuro); font-size: .88rem; }}
.st-key-sp_login {{
  background: #FFFFFF; border: 1px solid {_LINEA}; border-radius: 24px !important; padding: 1.8rem 1.8rem 1.4rem;
  box-shadow: 0 16px 40px rgba(15,23,42,.08); min-height: 690px !important; justify-content: center !important;
}}
.st-key-sp_login [data-testid='stTextInputRootElement'] {{ background: #F8FAFC !important; border-color: #CBD5E1 !important; }}
.st-key-sp_login [data-testid='stTextInputRootElement'] input {{ background: transparent !important; color: {_TINTA}; }}
.st-key-sp_login [data-testid='stForm'] {{ border: none; padding: 0; background: transparent; box-shadow: none; }}
.st-key-sp_login [data-testid='stHeading'] h3 {{ color: {_TINTA}; font-weight: 800; letter-spacing: -.01em; }}
.st-key-sp_login [data-testid='stBaseButton-primaryFormSubmit'],
.st-key-sp_login [data-testid='stBaseButton-primary'] {{
  background: {_AZUL} !important; border-color: {_AZUL} !important; color: #FFFFFF !important;
  border-radius: 12px !important; font-weight: 700; min-height: 2.9rem;
}}
.st-key-sp_login [data-testid='stBaseButton-primaryFormSubmit']:hover,
.st-key-sp_login [data-testid='stBaseButton-primary']:hover {{ background: {_AZUL_OSCURO} !important; }}
.sp-sello {{ display: inline-flex; align-items: center; gap: .4rem; background: {_AZUL_CLARO}; color: {_AZUL_OSCURO};
  border-radius: 999px; padding: .28rem .85rem; font-size: .82rem; font-weight: 700; letter-spacing: .02em; }}
.sp-logo-negocio {{ display: block; max-height: 96px; max-width: 220px; width: auto; margin: .4rem 0 0 0; }}
.sp-ayuda {{ text-align: center; color: {_GRIS}; font-size: .9rem; margin-top: .4rem; }}
.sp-ayuda a {{ color: #128C4A; font-weight: 700; text-decoration: none; }}
@media (max-width: 900px) {{
  .sp-hero, .st-key-sp_login {{ min-height: 0; }}
  .sp-hero {{ padding: 1.5rem 1.4rem; }}
  .st-key-sp_login {{ min-height: 0 !important; }}
  .sp-hero h1 {{ font-size: 1.8rem; }}
}}
</style>"""


def _logo(ruta: Path) -> str:
    tipo = "image/svg+xml" if ruta.suffix == ".svg" else "image/png"
    return f"data:{tipo};base64,{base64.b64encode(ruta.read_bytes()).decode('ascii')}"


def _indice_plan() -> int:
    nombres = [p.nombre for p in sava.PLANES]
    return nombres.index(sava.PRODUCTO) if sava.PRODUCTO in nombres else 0


def _nivel_html(i: int) -> str:
    """Barra de nivel del plan. La portada nunca se cae por ella: si falta el dato, no se pinta."""
    try:
        tiene, total = sava.nivel_plan(i)
    except Exception:  # p. ej. un servidor con una versión vieja de core.sava en memoria
        return ""
    if not total:
        return ""
    return (f"<div class='sp-nivel'><div class='sp-barra'><span style='width:{round(tiene * 100 / total)}%'></span></div>"
            f"<small>{tiene} de {total} funciones y servicios de SAVA</small></div>")


def hero_html(logo_sava_blanco: Path) -> str:
    """Panel izquierdo: SAVA, el plan de este programa y lo que trae."""
    i = _indice_plan()
    plan = sava.PLANES[i]
    puntos = "".join(f"<li>{escape(x)}</li>" for x in plan.incluye[:6])
    return (
        "<div class='sp-hero'>"
        f"<img src='{_logo(logo_sava_blanco)}' alt='SAVA Software'>"
        f"<span class='sp-plan'>Plan {escape(sava.PRODUCTO)} · {escape(plan.etiqueta)}</span>"
        f"<h1>{escape(sava.PRODUCTO)}<br><span>{escape(sava.LEMA)}</span></h1>"
        f"<p>{escape(plan.para_quien)}</p>"
        f"<ul>{puntos}</ul>"
        + _nivel_html(i)
        + "</div>"
    )


@contextmanager
def portada(logo_sava_blanco: Path, negocio: str, pie: bool = True, logo_negocio: str = "") -> Iterator[None]:
    """Pinta la portada y deja abierto el panel derecho para el formulario de acceso de cada programa.

    `pie=False` cuando el programa ya pinta su propio pie de SAVA. `logo_negocio`: imagen como data URI.
    """
    cliente = marca_cliente.actual()
    st.html(_CSS)
    with st.container(key="sp_portada"):
        izq, der = st.columns(2, gap="large", vertical_alignment="center")
        with izq:
            try:
                hero = marca_cliente.hero_html(cliente) if cliente else hero_html(logo_sava_blanco)
            except Exception:  # la portada nunca impide entrar al programa
                hero = (f"<div class='sp-hero'><img src='{_logo(logo_sava_blanco)}' alt='SAVA Software'>"
                        f"<h1>{escape(sava.PRODUCTO)}<br><span>{escape(sava.LEMA)}</span></h1></div>")
            st.html(hero)
        with der, st.container(key="sp_login"):
            sello = "Acceso seguro" if cliente else f"{sava.PRODUCTO} · Acceso seguro"
            st.html(f"<span class='sp-sello'>{escape(sello)}</span>")
            if logo_negocio and not cliente:  # el del cliente ya va grande en el panel
                st.html(f"<img class='sp-logo-negocio' src='{escape(logo_negocio)}' alt='{escape(negocio)}'>")
            st.subheader(negocio, anchor=False)
            yield
            st.html(
                "<div class='sp-ayuda'>¿Problemas para entrar? "
                f"<a href='{escape(sava.enlace_soporte(negocio, 'Acceso'))}' target='_blank' "
                f"rel='noopener noreferrer'>Escríbanos por WhatsApp {escape(sava.TELEFONO)}</a></div>"
            )
    if pie:
        st.html(marca.CSS + marca.bloque_html())
