"""Tarjeta de marca de SAVA: lema nuevo, logo, enlace y botones de WhatsApp e Instagram."""
from __future__ import annotations

from core import sava
from views import marca


def test_lema_nuevo_y_sin_el_viejo():
    assert sava.LEMA == "SAVA lleva la tecnología a tu negocio para hacerlo crecer"
    assert "IA para pymes" not in sava.LEMA + sava.FIRMA + marca.CSS


def test_tarjeta_de_pie():
    pie = marca.bloque_html()
    for texto in ("SAVA Software", "tecnología a tu negocio", "savasoftware.streamlit.app", "WhatsApp", "Instagram"):
        assert texto in pie
    assert f"https://wa.me/{sava.WHATSAPP}?text=" in pie and sava.INSTAGRAM in pie
    assert pie.count("target='_blank'") == 3 and "svm-pie" in pie and "svm-derechos" not in pie
    assert "322 207 4527</span></a>" in pie and "@savasoftware</span></a>" in pie and "Hecho por" in pie
    assert "url(data:image/png;base64," in marca.CSS  # el colibrí está en assets/


def test_tarjeta_toma_el_color_del_negocio():
    assert "--sb-suave" in marca.CSS and "style=" not in marca.bloque_html()
    assert "style='--svc:#5EC9BB'" in marca.bloque_html(acento="#5EC9BB")
    assert "style=" not in marca.bloque_html(acento="red;}x{")


def test_tarjeta_lateral_con_derechos():
    lateral = marca.bloque_html(lateral=True, derechos=True, mensaje_wa="Hola & chao")
    assert "svm-lateral" in lateral and sava.DERECHOS in lateral
    assert "Hola%20%26%20chao" in lateral
