"""Informe en PDF de ventas, inventario y pedido sugerido."""
from __future__ import annotations

from datetime import date

import pandas as pd
from fpdf import FPDF

from core import kilo
from core.analisis import Kpis
from core.money import format_cop
from core.paleta import SAVA, Paleta, rgb


def _t(texto: object) -> str:
    """Las fuentes base del PDF usan latin-1: tildes y ñ sí, emojis y rayas largas no."""
    s = str(texto).replace("—", "-").replace("–", "-").replace("•", "-").replace("’", "'")
    return s.encode("latin-1", "replace").decode("latin-1")


class _PDF(FPDF):
    def __init__(self, negocio: str, paleta: Paleta = SAVA) -> None:
        super().__init__(orientation="P", unit="mm", format="Letter")
        self.negocio = negocio
        self.primario, self.tinta, self.gris = rgb(paleta.primario), rgb(paleta.tinta), rgb(paleta.gris)
        self.set_auto_page_break(auto=True, margin=15)

    def header(self) -> None:
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(*self.primario)
        self.cell(0, 8, _t(self.negocio), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*self.primario)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*self.gris)
        self.cell(0, 5, _t(f"Hecho con SAVA Stock · SAVA Software · página {self.page_no()}"), align="C")


def _titulo(pdf: _PDF, texto: str) -> None:
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(*pdf.primario)
    pdf.cell(0, 7, _t(texto), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)


def _tabla(pdf: _PDF, df: pd.DataFrame, columnas: list[tuple[str, str, int, str]]) -> None:
    """columnas: (campo, encabezado, ancho_mm, tipo) con tipo 'txt' | 'int' | 'cop'."""
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(*pdf.primario)
    pdf.set_text_color(255, 255, 255)
    for _, enc, ancho, tipo in columnas:
        pdf.cell(ancho, 6, _t(enc), border=0, fill=True, align="L" if tipo == "txt" else "R")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(0, 0, 0)
    if df.empty:
        pdf.cell(0, 6, "Sin datos.", new_x="LMARGIN", new_y="NEXT")
        return
    for k, fila in enumerate(df.itertuples(index=False)):
        pdf.set_fill_color(242, 245, 250) if k % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        for campo, _, ancho, tipo in columnas:
            v = getattr(fila, campo)
            if tipo == "cop":
                txt, al = format_cop(int(v)), "R"
            elif tipo == "int":
                txt, al = f"{int(v):,}".replace(",", "."), "R"
            elif tipo == "der":
                txt, al = str(v)[:20], "R"
            else:
                txt, al = str(v)[:48], "L"
            pdf.cell(ancho, 6, _t(txt), fill=True, align=al)
        pdf.ln()


def _con_cantidad(df: pd.DataFrame, col: str, por_kilo, nueva: str = "cant") -> pd.DataFrame:
    """Agrega la columna `nueva` con la cantidad para leer: gramos como «1,25 kg» en los productos por kilo."""
    if df.empty:
        return df.assign(**{nueva: []})
    kg = [False] * len(df) if por_kilo is None else [bool(x) for x in por_kilo]
    return df.assign(**{nueva: [kilo.formato_peso(v) if k else f"{int(v):,}".replace(",", ".")
                                for v, k in zip(df[col], kg, strict=True)]})


def generar(
    negocio: str,
    desde: date,
    hasta: date,
    k: Kpis,
    top: pd.DataFrame,
    cats: pd.DataFrame,
    medios: pd.DataFrame,
    pedido: pd.DataFrame,
    resumen: str,
    generado_local: str,
    paleta: Paleta = SAVA,
) -> bytes:
    pdf = _PDF(negocio, paleta)
    pdf.add_page()
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*pdf.gris)
    pdf.cell(
        0, 6, _t(f"Informe de ventas e inventario · {desde:%d/%m/%Y} a {hasta:%d/%m/%Y} · generado {generado_local}"),
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.set_text_color(0, 0, 0)

    _titulo(pdf, "Indicadores")
    datos = [
        ("Ventas", format_cop(k.ventas)),
        ("Número de ventas", str(k.num_ventas)),
        ("Ticket promedio", format_cop(k.ticket_promedio)),
        ("Utilidad bruta", f"{format_cop(k.utilidad_bruta)} ({k.margen})"),
        ("Descuentos dados", format_cop(k.descuentos)),
        ("Unidades vendidas", str(k.unidades)),
    ]
    pdf.set_font("Helvetica", "", 10)
    for etiqueta, valor in datos:
        pdf.cell(60, 6, _t(etiqueta))
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(0, 6, _t(valor), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)

    _titulo(pdf, "Resumen")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 5, _t(resumen))

    _titulo(pdf, "Productos más vendidos")
    top = _con_cantidad(top, "unidades", top["por_kilo"] if "por_kilo" in top else None)
    _tabla(pdf, top, [("nombre", "Producto", 95, "txt"), ("cant", "Cantidad", 25, "der"),
                      ("ventas", "Ventas", 35, "cop"), ("utilidad", "Utilidad", 35, "cop")])
    _titulo(pdf, "Ventas por categoría")
    _tabla(pdf, cats, [("categoria", "Categoría", 95, "txt"), ("unidades", "Unidades", 25, "int"),
                       ("ventas", "Ventas", 35, "cop")])
    _titulo(pdf, "Ventas por medio de pago")
    _tabla(pdf, medios, [("medio_pago", "Medio de pago", 95, "txt"), ("num", "Ventas", 25, "int"),
                         ("ventas", "Valor", 35, "cop")])
    _titulo(pdf, "Qué pedir al proveedor")
    kg = pedido["unidad_venta"].map(kilo.es_kg) if "unidad_venta" in pedido else None
    pedido = _con_cantidad(_con_cantidad(_con_cantidad(pedido, "stock", kg, "c_stock"), "stock_minimo", kg, "c_min"),
                           "pedir_unidades", kg, "c_pedir")
    _tabla(pdf, pedido, [("nombre", "Producto", 85, "txt"), ("c_stock", "Stock", 18, "der"),
                         ("c_min", "Mínimo", 18, "der"), ("c_pedir", "Pedir", 18, "der"),
                         ("costo_estimado", "Costo aprox.", 40, "cop")])
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*pdf.gris)
    pdf.multi_cell(0, 4, _t("Este informe es interno. SAVA no emite factura electrónica DIAN; "
                            "las facturas se emiten con el facturador del negocio."))
    return bytes(pdf.output())
