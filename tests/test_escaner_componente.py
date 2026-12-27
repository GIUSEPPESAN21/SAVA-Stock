"""El escáner de la cámara no carga nada de internet y no deja pasar lecturas malas de EAN."""
from __future__ import annotations

import re
from pathlib import Path

CARPETA = Path(__file__).resolve().parent.parent / "views" / "escaner_web"


def test_el_componente_solo_usa_archivos_propios():
    html = (CARPETA / "index.html").read_text(encoding="utf-8")
    fuentes = re.findall(r"<script[^>]*src=\"([^\"]+)\"", html)
    assert fuentes == ["zxing-library-0.23.0.min.js", "escaner.js"]
    assert "http://" not in html and "https://" not in html
    for nombre in fuentes:
        assert (CARPETA / nombre).is_file()
    assert (CARPETA / "LICENSE-zxing-library.txt").is_file()


def test_solo_escucha_a_su_pagina_y_revisa_los_ean():
    js = (CARPETA / "escaner.js").read_text(encoding="utf-8")
    assert "ev.source !== window.parent" in js  # mensajes de otras páginas se ignoran
    assert "!esCode128 && !soloDigitosValidos(texto)" in js  # EAN/UPC con dígito de control malo no pasan
    assert "LECTURAS_IGUALES = 2" in js
    assert "fetch(" not in js and "XMLHttpRequest" not in js  # la imagen nunca sale del celular
