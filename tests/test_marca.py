"""Tarjeta de marca de SAVA: lema nuevo, logo, enlace y botones de WhatsApp e Instagram."""
from __future__ import annotations

from core import sava
from views import marca


def test_lema_nuevo_y_sin_el_viejo():
    assert sava.LEMA == "SAVA Lleva La Tecnología A Tu Negocio Para Hacerlo Crecer"
    assert "IA para pymes" not in sava.LEMA + sava.FIRMA + marca.CSS


def test_tarjeta_de_pie():
    pie = marca.bloque_html()
    for texto in ("SAVA Software", "Tecnología A Tu Negocio", "savasoftware.streamlit.app", "WhatsApp", "Instagram"):
        assert texto in pie
    assert f"https://wa.me/{sava.WHATSAPP}?text=" in pie and sava.INSTAGRAM in pie
    assert pie.count("target='_blank'") == 3 and "svm-pie" in pie and "svm-derechos" not in pie
    assert pie.count("Da clic aquí</span></a>") == 2 and "Hecho por" in pie
    assert "url(data:image/png;base64," in marca.CSS  # el logo está en assets/


def test_tarjeta_toma_los_colores_del_programa():
    for variable in ("--sb-primario", "--sb-tinta", "--sb-linea"):
        assert variable in marca.CSS
    for ajeno in ("#25D366", "#6D28D9", "#0D1117"):  # ni verde de WhatsApp, ni degradado de Instagram, ni grafito fijo
        assert ajeno not in marca.CSS
    assert "style=" not in marca.bloque_html()
    assert "style='--sv-boton:#0F766E'" in marca.bloque_html(colores={"boton": "#0F766E"})
    assert "style=" not in marca.bloque_html(colores={"boton": "red;}x{", "otra": "#0F766E"})


def test_logo_negro_en_claro_y_blanco_en_oscuro():
    assert "--sv-logo: brightness(0)" in marca.CSS and "--sv-logo: none" in marca.CSS
    assert "svm-oscura" not in marca.bloque_html() and "svm-oscura" in marca.bloque_html(lateral=True, oscuro=True)


def test_tarjeta_lateral_con_derechos():
    lateral = marca.bloque_html(lateral=True, derechos=True, mensaje_wa="Hola & chao")
    assert "svm-lateral" in lateral and sava.DERECHOS in lateral
    assert "Hola%20%26%20chao" in lateral


def test_la_frase_vieja_no_vuelve():
    """Pedido de Joseph (1-ene-2027): en todas las pantallas va el lema, y se dice «visita gratis»."""
    from pathlib import Path

    raiz = Path(__file__).resolve().parents[1]
    for carpeta in ("core", "views"):
        for archivo in (raiz / carpeta).glob("*.py"):
            texto = archivo.read_text(encoding="utf-8").lower()
            assert "bajo control" not in texto, archivo.name
            assert "diagnóstico gratis" not in texto and "mi diagnóstico" not in texto, archivo.name
