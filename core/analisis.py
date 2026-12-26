"""Indicadores de ventas e inventario y resumen en palabras."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

from core import kilo
from core.money import format_cop, format_percent


@dataclass
class Kpis:
    ventas: int
    num_ventas: int
    ticket_promedio: int
    utilidad_bruta: int
    descuentos: int
    unidades: int

    @property
    def margen(self) -> str:
        return format_percent(self.utilidad_bruta, self.ventas)


def filtrar(ventas: pd.DataFrame, items: pd.DataFrame, desde: date, hasta: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ventas activas con fecha local entre `desde` y `hasta` (inclusive) y sus ítems."""
    v = ventas[
        (ventas["estado"] == "activa")
        & (ventas["fecha_local"] >= desde.isoformat())
        & (ventas["fecha_local"] <= hasta.isoformat())
    ]
    i = items[items["venta_id"].isin(v["id"])]
    return v, i


def unidades_contables(i: pd.DataFrame) -> pd.Series:
    """Unidades de cada renglón para los totales: una venta por kilo cuenta como 1 (sus gramos no son unidades)."""
    if i.empty:
        return pd.Series(dtype="int64")
    return i["unidades"].where(i["modo"] != kilo.KG, 1).astype("int64")


def kpis(v: pd.DataFrame, i: pd.DataFrame) -> Kpis:
    total = int(v["total"].sum())
    n = len(v)
    return Kpis(
        ventas=total,
        num_ventas=n,
        ticket_promedio=total // n if n else 0,
        utilidad_bruta=total - int(v["costo_total"].sum()),
        descuentos=int(v["descuento"].sum()),
        unidades=int(unidades_contables(i).sum()),
    )


def por_dia(v: pd.DataFrame) -> pd.DataFrame:
    return v.groupby("fecha_local", as_index=False).agg(ventas=("total", "sum"), num=("id", "count"))


def por_hora(v: pd.DataFrame) -> pd.DataFrame:
    if v.empty:
        return pd.DataFrame(columns=["hora", "ventas", "num"])
    h = v.assign(hora=v["hora_local"].str[:2].astype(int))
    return h.groupby("hora", as_index=False).agg(ventas=("total", "sum"), num=("id", "count"))


def por_medio(v: pd.DataFrame) -> pd.DataFrame:
    return v.groupby("medio_pago", as_index=False).agg(ventas=("total", "sum"), num=("id", "count"))


def top_productos(i: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    if i.empty:
        return pd.DataFrame(columns=["sku", "nombre", "unidades", "ventas", "utilidad", "por_kilo"])
    # En los productos por kilo `unidades` son gramos; `por_kilo` le dice a la pantalla cómo mostrarlos.
    g = i.assign(por_kilo=i["modo"] == kilo.KG).groupby(["sku", "nombre"], as_index=False).agg(
        unidades=("unidades", "sum"), ventas=("total_linea", "sum"), costo=("costo_linea", "sum"),
        por_kilo=("por_kilo", "any"),
    )
    g["utilidad"] = g["ventas"] - g["costo"]
    return g.drop(columns="costo").sort_values("ventas", ascending=False).head(n).reset_index(drop=True)


def por_categoria(i: pd.DataFrame, productos: pd.DataFrame) -> pd.DataFrame:
    if i.empty:
        return pd.DataFrame(columns=["categoria", "ventas", "unidades"])
    m = i.assign(unidades=unidades_contables(i)).merge(productos[["sku", "categoria"]], on="sku", how="left")
    m["categoria"] = m["categoria"].replace("", "Otros").fillna("Otros")
    return (
        m.groupby("categoria", as_index=False)
        .agg(ventas=("total_linea", "sum"), unidades=("unidades", "sum"))
        .sort_values("ventas", ascending=False)
        .reset_index(drop=True)
    )


def resumen_local(
    k: Kpis,
    top: pd.DataFrame,
    horas: pd.DataFrame,
    pedido: pd.DataFrame,
    desde: date,
    hasta: date,
) -> str:
    """Resumen en palabras sin IA externa: siempre disponible, nunca inventa cifras."""
    if k.num_ventas == 0:
        return f"Entre el {desde:%d/%m} y el {hasta:%d/%m} no hay ventas registradas."
    lineas = [
        f"Entre el {desde:%d/%m} y el {hasta:%d/%m} se vendieron {format_cop(k.ventas)} en {k.num_ventas} ventas "
        f"(ticket promedio {format_cop(k.ticket_promedio)}). La utilidad bruta fue {format_cop(k.utilidad_bruta)}, "
        f"un margen de {k.margen}."
    ]
    if not top.empty:
        t = top.iloc[0]
        cuanto = kilo.formato_peso(t["unidades"]) if bool(t.get("por_kilo", False)) else f"{int(t['unidades'])} unidades"
        lineas.append(f"El producto que más vendió fue {t['nombre']}: {cuanto}, "
                      f"{format_cop(int(t['ventas']))}.")
    if not horas.empty:
        h = horas.sort_values("ventas", ascending=False).iloc[0]
        lineas.append(f"La hora más fuerte fue de {int(h['hora']):02d}:00 a {int(h['hora']):02d}:59; "
                      "conviene tener caja con cambio y neveras llenas antes de esa hora.")
    if not pedido.empty:
        agotados = pedido[pedido["stock"] <= 0]
        nombres = ", ".join(pedido["nombre"].head(5))
        lineas.append(f"Hay {len(pedido)} productos para pedir ({len(agotados)} agotados). Los primeros: {nombres}.")
    else:
        lineas.append("Ningún producto está por debajo de su stock mínimo.")
    return " ".join(lineas)


def datos_para_ia(k: Kpis, top: pd.DataFrame, horas: pd.DataFrame, cats: pd.DataFrame, pedido: pd.DataFrame) -> str:
    """Datos agregados (sin datos personales) que se envían al modelo de IA."""
    partes = [
        f"ventas_total_cop={k.ventas}; num_ventas={k.num_ventas}; ticket_promedio_cop={k.ticket_promedio}; "
        f"utilidad_bruta_cop={k.utilidad_bruta}; margen={k.margen}; descuentos_cop={k.descuentos}",
        "top_productos=" + "; ".join(
            f"{r.nombre}: {kilo.formato_peso(r.unidades) if getattr(r, 'por_kilo', False) else f'{int(r.unidades)} und'}, "
            f"{int(r.ventas)} COP" for r in top.head(8).itertuples()
        ),
        "ventas_por_hora=" + "; ".join(f"{int(r.hora)}h: {int(r.ventas)} COP" for r in horas.itertuples()),
        "ventas_por_categoria=" + "; ".join(f"{r.categoria}: {int(r.ventas)} COP" for r in cats.itertuples()),
        "productos_para_pedir=" + "; ".join(
            f"{r.nombre}: stock {int(r.stock)}, pedir {int(r.pedir_unidades)}" for r in pedido.head(10).itertuples()
        ),
    ]
    return "\n".join(partes)


# ------------------------------------------------- análisis avanzado (SAVA Stock)


def periodo_anterior(desde: date, hasta: date) -> tuple[date, date]:
    """El periodo inmediatamente anterior, con el mismo número de días."""
    dias = (hasta - desde).days + 1
    return desde - timedelta(days=dias), desde - timedelta(days=1)


def variacion(actual: int, anterior: int) -> str | None:
    """Cambio porcentual con signo ("+12.5%"); None si no hay base para comparar."""
    if anterior == 0:
        return None
    pct = (Decimal(actual - anterior) / Decimal(anterior) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return f"{'+' if pct > 0 else ''}{pct}%"


def comparativo(actual: Kpis, anterior: Kpis) -> pd.DataFrame:
    """Tabla de indicadores del periodo frente al periodo anterior."""
    filas = [
        ("Ventas", actual.ventas, anterior.ventas, True),
        ("Utilidad bruta", actual.utilidad_bruta, anterior.utilidad_bruta, True),
        ("Ticket promedio", actual.ticket_promedio, anterior.ticket_promedio, True),
        ("Número de ventas", actual.num_ventas, anterior.num_ventas, False),
        ("Unidades vendidas", actual.unidades, anterior.unidades, False),
    ]
    return pd.DataFrame(
        [
            {"indicador": n, "actual": a, "anterior": b, "diferencia": a - b, "variacion": variacion(a, b) or "—",
             "en_pesos": pesos}
            for n, a, b, pesos in filas
        ]
    )


def clasificacion_abc(i: pd.DataFrame) -> pd.DataFrame:
    """Productos A (80 % de las ventas), B (siguiente 15 %) y C (último 5 %)."""
    columnas = ["sku", "nombre", "ventas", "unidades", "participacion", "clase"]
    if i.empty:
        return pd.DataFrame(columns=columnas)
    g = (
        i.assign(unidades=unidades_contables(i)).groupby(["sku", "nombre"], as_index=False)
        .agg(ventas=("total_linea", "sum"), unidades=("unidades", "sum"))
        .sort_values(["ventas", "sku"], ascending=[False, True])
        .reset_index(drop=True)
    )
    total = int(g["ventas"].sum())
    acumulado = 0
    clases, participacion = [], []
    for v in g["ventas"]:
        previo = acumulado
        acumulado += int(v)
        participacion.append(format_percent(int(v), total))
        # La clase depende de dónde EMPIEZA el producto en la curva acumulada.
        if total and previo * 100 < 80 * total:
            clases.append("A")
        elif total and previo * 100 < 95 * total:
            clases.append("B")
        else:
            clases.append("C")
    g["participacion"] = participacion
    g["clase"] = clases
    return g[columnas]


def resumen_abc(abc: pd.DataFrame) -> pd.DataFrame:
    """Cuántos productos y qué parte de las ventas tiene cada clase."""
    total = int(abc["ventas"].sum()) if not abc.empty else 0
    filas = []
    for clase, texto in (("A", "Los que mueven el negocio"), ("B", "Apoyo"), ("C", "Poco movimiento")):
        sub = abc[abc["clase"] == clase]
        filas.append({"clase": clase, "que_es": texto, "productos": len(sub),
                      "ventas": int(sub["ventas"].sum()), "participacion": format_percent(int(sub["ventas"].sum()), total)})
    return pd.DataFrame(filas)


def productos_quietos(inventario: pd.DataFrame, ventas: pd.DataFrame, items: pd.DataFrame, hoy: date,
                      dias: int = 30) -> pd.DataFrame:
    """Productos con existencias que no se han vendido en los últimos `dias` días.

    `valor_costo` es la plata quieta en bodega (existencias x costo).
    """
    columnas = ["sku", "nombre", "presentacion", "stock", "valor_costo", "ultima_venta"]
    if inventario.empty:
        return pd.DataFrame(columns=columnas)
    activas = ventas[ventas["estado"] == "activa"][["id", "fecha_local"]]
    m = items[["venta_id", "sku"]].merge(activas, left_on="venta_id", right_on="id", how="inner")
    ultima = m.groupby("sku")["fecha_local"].max().to_dict()
    corte = (hoy - timedelta(days=dias - 1)).isoformat()
    inv = inventario[inventario["stock"] > 0].copy()
    inv["ultima_venta"] = inv["sku"].map(lambda s: ultima.get(s, ""))
    quietos = inv[inv["ultima_venta"] < corte]
    return quietos.sort_values(["valor_costo", "sku"], ascending=[False, True])[columnas].reset_index(drop=True)


def detalle_ventas(v: pd.DataFrame, i: pd.DataFrame) -> pd.DataFrame:
    """Una fila por producto vendido, con fecha, hora y medio de pago (para Excel)."""
    columnas = ["venta", "fecha", "hora", "medio_pago", "producto", "modo", "cantidad", "unidades",
                "precio_unitario", "total_linea", "utilidad"]
    if v.empty or i.empty:
        return pd.DataFrame(columns=columnas)
    m = i.merge(v[["id", "fecha_local", "hora_local", "medio_pago"]], left_on="venta_id", right_on="id")
    m = m.sort_values(["venta_id", "sku"]).reset_index(drop=True)
    return pd.DataFrame({
        "venta": "V-" + m["venta_id"].astype(int).astype(str),
        "fecha": m["fecha_local"],
        "hora": m["hora_local"],
        "medio_pago": m["medio_pago"],
        "producto": m["nombre"],
        "modo": m["modo"],
        "cantidad": m["cantidad"].astype(int),
        "unidades": m["unidades"].astype(int),
        "precio_unitario": m["precio_unitario"].astype(int),
        "total_linea": m["total_linea"].astype(int),
        "utilidad": (m["total_linea"] - m["costo_linea"]).astype(int),
    })[columnas]
