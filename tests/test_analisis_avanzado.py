"""Análisis que SAVA Stock agrega sobre Basic."""
from datetime import date

import pandas as pd

from core import analisis


def _ventas():
    return pd.DataFrame({
        "id": [1, 2, 3, 4],
        "fecha_local": ["2026-12-01", "2026-12-05", "2026-12-08", "2026-12-08"],
        "hora_local": ["09:10", "10:00", "18:30", "19:00"],
        "total": [1000, 2000, 7000, 500],
        "costo_total": [600, 1200, 4000, 300],
        "descuento": [0, 0, 0, 0],
        "medio_pago": ["Efectivo", "Nequi", "Efectivo", "Efectivo"],
        "estado": ["activa", "activa", "activa", "anulada"],
    })


def _items():
    return pd.DataFrame({
        "venta_id": [1, 2, 3, 3, 4],
        "sku": ["A", "B", "A", "C", "D"],
        "nombre": ["Agua", "Bon", "Agua", "Cola", "Dulce"],
        "modo": ["unidad"] * 5,
        "cantidad": [1, 2, 6, 1, 1],
        "unidades": [1, 2, 6, 1, 1],
        "precio_unitario": [1000, 1000, 1000, 1000, 500],
        "total_linea": [1000, 2000, 6000, 1000, 500],
        "costo_linea": [600, 1200, 3400, 600, 300],
    })


def test_periodo_anterior_y_variacion():
    assert analisis.periodo_anterior(date(2026, 12, 8), date(2026, 12, 14)) == (date(2026, 12, 1), date(2026, 12, 7))
    assert analisis.periodo_anterior(date(2026, 12, 9), date(2026, 12, 9)) == (date(2026, 12, 8), date(2026, 12, 8))
    assert analisis.variacion(1125, 1000) == "+12.5%"
    assert analisis.variacion(900, 1000) == "-10.0%"
    assert analisis.variacion(1000, 1000) == "0.0%"
    assert analisis.variacion(500, 0) is None


def test_comparativo():
    v, i = analisis.filtrar(_ventas(), _items(), date(2026, 12, 5), date(2026, 12, 8))
    va, ia = analisis.filtrar(_ventas(), _items(), date(2026, 12, 1), date(2026, 12, 4))
    comp = analisis.comparativo(analisis.kpis(v, i), analisis.kpis(va, ia))
    fila = comp.set_index("indicador").loc["Ventas"]
    assert (fila["actual"], fila["anterior"], fila["diferencia"], fila["variacion"]) == (9000, 1000, 8000, "+800.0%")
    assert comp["en_pesos"].tolist() == [True, True, True, False, False]


def test_clasificacion_abc():
    v, i = analisis.filtrar(_ventas(), _items(), date(2026, 12, 1), date(2026, 12, 8))
    abc = analisis.clasificacion_abc(i)
    # Agua 7.000 (70 %), Bon 2.000 (20 %), Cola 1.000 (10 %): la anulada no cuenta.
    # Bon empieza en el 70 % acumulado (< 80 %) → A; Cola empieza en el 90 % (< 95 %) → B.
    assert abc["sku"].tolist() == ["A", "B", "C"]
    assert abc["clase"].tolist() == ["A", "A", "B"]
    assert abc["participacion"].tolist() == ["70.0%", "20.0%", "10.0%"]
    res = analisis.resumen_abc(abc).set_index("clase")
    assert res.loc["A", "productos"] == 2 and res.loc["A", "ventas"] == 9000
    assert res.loc["C", "productos"] == 0
    assert analisis.clasificacion_abc(i.iloc[0:0]).empty
    assert analisis.resumen_abc(analisis.clasificacion_abc(i.iloc[0:0]))["productos"].sum() == 0


def test_productos_quietos():
    inv = pd.DataFrame({
        "sku": ["A", "B", "C", "D", "E"],
        "nombre": ["Agua", "Bon", "Cola", "Dulce", "Sin vender"],
        "presentacion": [""] * 5,
        "stock": [5, 3, 0, 4, 2],
        "valor_costo": [3000, 1800, 0, 1200, 9000],
    })
    q = analisis.productos_quietos(inv, _ventas(), _items(), date(2026, 12, 9), dias=7)
    # B vendió el 5/12 (dentro de 7 días); A el 8/12; C sin stock; D solo en venta anulada; E nunca.
    assert q["sku"].tolist() == ["E", "D"]
    assert q["ultima_venta"].tolist() == ["", ""]
    q2 = analisis.productos_quietos(inv, _ventas(), _items(), date(2026, 12, 9), dias=3)
    assert q2["sku"].tolist() == ["E", "B", "D"]
    assert analisis.productos_quietos(inv.iloc[0:0], _ventas(), _items(), date(2026, 12, 9)).empty


def test_detalle_ventas():
    v, i = analisis.filtrar(_ventas(), _items(), date(2026, 12, 1), date(2026, 12, 8))
    d = analisis.detalle_ventas(v, i)
    assert len(d) == 4
    assert d.iloc[0]["venta"] == "V-1" and d.iloc[0]["utilidad"] == 400
    assert d["total_linea"].sum() == 10000
    assert analisis.detalle_ventas(v.iloc[0:0], i).empty


def test_niveles_de_plan_crecen():
    from core import sava

    basic, stock, licencia = (sava.nivel_plan(i) for i in range(3))
    assert basic[0] < stock[0] < licencia[0] == licencia[1]
    assert len({len(f) for f in sava.COMPARATIVO}) == 1


def test_ventajas_de_stock_sobre_basic():
    from core import sava

    extra = sava.ventajas(0, 1)
    assert "Kardex por producto (historia con saldo)" in extra and "Resumen del negocio con IA" in extra
    assert sava.ventajas(1, 1) == []
