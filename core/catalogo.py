"""Catálogo base de un estanco colombiano y carga masiva.

`data/catalogo_estanco_base.csv` trae los productos que suele manejar un
estanco del Valle (aguardiente, ron, whisky, cerveza por lata y canasta,
gaseosas, hielo, cigarrillos y pasabocas). Los precios de ese archivo son
DE EJEMPLO para el demo: no son los precios del negocio y se deben
reemplazar con los reales durante la instalación.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from core import kilo
from core.money import parse_pesos, round_half_up_pesos

RUTA_CATALOGO = Path(__file__).resolve().parent.parent / "data" / "catalogo_estanco_base.csv"

COLUMNAS_CARGA = [
    "categoria",
    "nombre",
    "presentacion",
    "unidades_paquete",
    "precio_venta",
    "precio_paquete",
    "costo",
    "stock_minimo",
    "stock_inicial",
    "codigo_barras",
    "unidad_venta",
]
# `unidad_venta` es opcional al cargar: las plantillas viejas (sin esa columna) se siguen cargando y todo queda
# «por unidad». «kg» = se vende por kilo: precio y costo por kilo, stock mínimo y stock inicial en GRAMOS.
COLUMNA_UNIDAD = "unidad_venta"


def leer_catalogo_base(ruta: Path = RUTA_CATALOGO) -> pd.DataFrame:
    return pd.read_csv(ruta, dtype=str, keep_default_na=False)


def ean13_interno(n: int) -> str:
    """EAN-13 de uso interno (prefijo GS1 20-29 reservado para la tienda), con dígito de control."""
    base = f"20{n:010d}"
    suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(base))
    return base + str((10 - suma % 10) % 10)


def costo_estimado(precio: int, margen_pct: int = 28) -> int:
    """Costo de ejemplo: precio menos el margen, redondeado a la centena."""
    bruto = precio * (100 - margen_pct) / 100
    return round_half_up_pesos(bruto / 100) * 100


def plantilla_carga(catalogo: pd.DataFrame | None = None) -> pd.DataFrame:
    """Plantilla de Excel para que el negocio llene sus precios, costos y stock reales."""
    cat = leer_catalogo_base() if catalogo is None else catalogo
    return pd.DataFrame(
        {
            "categoria": cat["categoria"],
            "nombre": cat["nombre"],
            "presentacion": cat["presentacion"],
            "unidades_paquete": cat["unidades_paquete"].astype(int),
            "precio_venta": 0,
            "precio_paquete": 0,
            "costo": 0,
            "stock_minimo": cat["stock_minimo"].astype(int),
            "stock_inicial": 0,
            "codigo_barras": "",
            COLUMNA_UNIDAD: kilo.UNIDAD,
        },
        columns=COLUMNAS_CARGA,
    )


def validar_carga(df: pd.DataFrame) -> tuple[list[dict], list[str]]:
    """Valida una plantilla llenada. Devuelve (filas válidas, errores por fila)."""
    faltan = [c for c in COLUMNAS_CARGA if c not in df.columns and c != COLUMNA_UNIDAD]
    if faltan:
        return [], [f"Faltan columnas: {', '.join(faltan)}"]
    filas, errores = [], []
    for k, r in enumerate(df.fillna("").to_dict("records"), start=2):
        nombre = str(r["nombre"]).strip()
        if not nombre:
            continue
        try:
            fila = {
                "categoria": str(r["categoria"]).strip() or "Otros",
                "nombre": nombre,
                "presentacion": str(r["presentacion"]).strip(),
                "unidades_paquete": max(int(parse_pesos(r["unidades_paquete"] or 1)), 1),
                "precio_venta": parse_pesos(r["precio_venta"] or 0),
                "precio_paquete": parse_pesos(r["precio_paquete"] or 0),
                "costo": parse_pesos(r["costo"] or 0),
                "stock_minimo": parse_pesos(r["stock_minimo"] or 0),
                "stock_inicial": parse_pesos(r["stock_inicial"] or 0),
                "codigo_barras": str(r["codigo_barras"]).strip().removesuffix(".0"),
                "unidad_venta": kilo.unidad_valida(r.get(COLUMNA_UNIDAD, "")),
            }
        except ValueError as exc:
            errores.append(f"Fila {k} ({nombre}): {exc}")
            continue
        if fila["precio_venta"] <= 0:
            errores.append(f"Fila {k} ({nombre}): falta el precio de venta.")
            continue
        if fila["unidad_venta"] == kilo.KG and fila["unidades_paquete"] > 1:
            errores.append(f"Fila {k} ({nombre}): un producto por kilo no se vende por paquete.")
            continue
        if fila["unidades_paquete"] > 1 and fila["precio_paquete"] <= 0:
            errores.append(f"Fila {k} ({nombre}): falta el precio del paquete.")
            continue
        filas.append(fila)
    return filas, errores
