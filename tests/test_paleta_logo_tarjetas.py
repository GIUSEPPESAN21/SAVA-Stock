"""Color y logo de cada negocio, y las tarjetas que reemplazan las tablas."""
from __future__ import annotations

import io

import pytest
from PIL import Image

from core import logo, paleta, tenants
from core.money import format_cop
from core.storage import MemoryBackend
from views import tarjetas


@pytest.mark.parametrize("color", ["#0F766E", "#FFD21A", "#E11D48", "#111111", "#FFFFFF", "#c9a227"])
def test_cualquier_color_deja_los_textos_legibles(color):
    p = paleta.de_color(color)
    assert paleta.contraste(p.primario, "#FFFFFF") >= 4.5  # texto blanco sobre botones
    assert paleta.contraste(p.suave, p.tinta) >= 4.5  # acentos sobre la barra lateral
    assert paleta.contraste(p.gris, p.fondo) >= 4.5
    assert p.css().startswith(":root{--sb-primario:#") and "--sb-sobre-oscuro:" in p.css()


def test_color_vacio_es_sava_y_uno_malo_se_rechaza():
    assert paleta.de_color("") is paleta.SAVA is paleta.de_color("#1d4ed8")
    assert paleta.de_color("#2563eb") is paleta.SAVA  # guardado con el azul anterior
    for malo in ("rojo", "#12", "#GGGGGG", "#fff;}body{display:none"):
        with pytest.raises(ValueError):
            paleta.validar_color(malo)


def test_personalizar_y_pausar_quedan_en_el_registro():
    b = MemoryBackend()
    d = tenants.Directorio(b)
    d.crear("Ana", "ana", "general", color="#0f766e")
    d.personalizar("ana", logo="abc")
    d.activar("ana", False)
    n = tenants.Directorio(b).obtener("ana")
    assert (n.color, n.logo, n.activo) == ("#0F766E", "abc", False) and n.ruta_logo == "negocios/ana/logo.png"
    assert d.personalizar("ana", color="").paleta is paleta.SAVA
    with pytest.raises(tenants.NegocioError):
        d.personalizar("ana", color="verde")
    with pytest.raises(tenants.NegocioError):
        d.activar("nadie", True)


def test_enlaces_inventados_no_gastan_consultas():
    class Cuenta(MemoryBackend):
        lecturas = 0

        def load(self):
            self.lecturas += 1
            return super().load()

    b = Cuenta()
    d = tenants.Directorio(b)
    for k in range(50):
        assert d.obtener(f"no-existe-{k}") is None
    assert d.obtener("../../otro") is None
    assert b.lecturas <= 2


def test_logo_se_achica_y_se_vuelve_png():
    buf = io.BytesIO()
    Image.new("RGB", (2000, 500), "#C9A227").save(buf, "JPEG")
    png = logo.preparar(buf.getvalue())
    assert Image.open(io.BytesIO(png)).size == (480, 120) and png.startswith(b"\x89PNG")
    assert len(logo.version(png)) == 16
    for malo in (b"no es imagen", b"<svg onload=alert(1)>", b"x" * (logo.PESO_MAXIMO + 1)):
        with pytest.raises(logo.LogoError):
            logo.preparar(malo)


def test_las_tarjetas_escapan_lo_que_escribe_el_cliente():
    malo = "<script>alert(1)</script> $5"
    html = tarjetas.html_tarjetas([tarjetas.Tarjeta(malo, malo, [(malo, "raro")], [(malo, malo)], (malo, malo), malo)])
    html += tarjetas.html_filas([tarjetas.Fila(malo, malo, malo, malo, (malo, tarjetas.OK))])
    assert "<script" not in html and "$" not in html and "sj-et-neutro" in html


def test_tarjetas_que_se_repiten():
    cierre = {"fecha_local": "2026-12-20", "num_ventas": 9, "efectivo_contado": 100, "base_inicial": 1,
              "ventas_efectivo": 2, "efectivo_esperado": 3, "ventas_otros_medios": 4, "nota": ""}
    etiqueta = lambda d: tarjetas.tarjeta_cierre({**cierre, "diferencia": d}, format_cop).etiquetas[0][0]  # noqa: E731
    assert etiqueta(0) == "Cuadró" and etiqueta(500).startswith("Sobran") and etiqueta(-500) == "Faltan $ 500"
    assert tarjetas.fecha_corta("2026-12-13") == "13/12/2026" and tarjetas.fecha_corta("ayer") == "ayer"
    assert tarjetas.decimal1(2.25).startswith("2,") and tarjetas.decimal1("x") == "x"
    assert tarjetas.fila_medio({"medio_pago": "Nequi", "num": 1, "ventas": 5}, format_cop).detalle == "1 venta"
    item = {"nombre": "Ron", "cantidad": 2, "unidades": 12, "modo": "paquete", "precio_unitario": 10, "total_linea": 20}
    assert "2 paq. · 12 und." in tarjetas.fila_item(item, format_cop).detalle
