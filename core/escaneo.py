"""Qué hacer con un código escaneado: buscarlo en el catálogo y decir cómo agregarlo a la venta.

Módulo puro (pandas, sin Streamlit), igual en SAVA Stock y SAVA Basic. Orden de búsqueda:
1. El código exacto del catálogo (o el mismo GTIN con otro largo: UPC-A = EAN-13 con 0 delante).
2. Si es un código de balanza GS1 (24/29 peso, 25/26/27 precio), el producto cuyo código es el del
   artículo (los 5 dígitos de la balanza, o el código de balanza con valor 00000).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from core import codigos, kilo

PRODUCTO = "producto"  # se agrega 1 unidad (o se pide el peso si es por kilo)
PESO = "peso"  # código de balanza con gramos
PRECIO = "precio"  # código de balanza con precio
NO_EXISTE = "no_existe"
INVALIDO = "invalido"


@dataclass(frozen=True)
class Resultado:
    tipo: str
    codigo: str
    sku: str = ""
    nombre: str = ""
    gramos: int = 0
    precio: int = 0
    mensaje: str = ""


def _clave(codigo: str) -> str:
    """Clave de comparación: el GTIN en 14 dígitos si es válido; si no, el código tal cual."""
    return codigos.gtin14(codigo) or codigo


def buscar_codigo(productos: pd.DataFrame, codigo: str, solo_activos: bool = True) -> pd.DataFrame:
    """Productos cuyo código de barras es `codigo` (acepta el mismo GTIN con o sin ceros delante)."""
    activos = productos[productos["activo"] == 1] if solo_activos else productos
    codigo = codigos.normalizar(codigo)
    if not codigo or activos.empty:
        return activos.head(0)
    clave = _clave(codigo)
    guardados = activos["codigo_barras"].map(lambda c: _clave(codigos.normalizar(c)))
    return activos[guardados == clave]


def buscar_articulo(productos: pd.DataFrame, articulo: str) -> pd.DataFrame:
    """Productos activos registrados con el código de artículo de balanza `articulo` (5 dígitos)."""
    activos = productos[productos["activo"] == 1]
    if not articulo or activos.empty:
        return activos.head(0)
    return activos[activos["codigo_barras"].map(codigos.codigo_articulo) == articulo]


def interpretar(productos: pd.DataFrame, texto: object) -> Resultado:
    """Traduce lo escaneado a una acción de venta (sin tocar la base)."""
    lectura = codigos.leer(texto)
    if not lectura.codigo:
        return Resultado(INVALIDO, "", mensaje=lectura.mensaje)
    exacto = buscar_codigo(productos, lectura.codigo)
    if len(exacto) == 1:
        p = exacto.iloc[0]
        return Resultado(PRODUCTO, lectura.codigo, sku=str(p["sku"]), nombre=str(p["nombre"]))
    if len(exacto) > 1:
        return Resultado(NO_EXISTE, lectura.codigo, mensaje=f"El código {lectura.codigo} está en varios productos.")
    if lectura.formato and not lectura.valido:
        return Resultado(INVALIDO, lectura.codigo, mensaje=lectura.mensaje)
    var = lectura.variable
    if var is None and lectura.codigo.isdigit() and len(lectura.codigo) <= 5:
        # Número corto de balanza (PLU) escrito a mano: «123» encuentra el producto registrado como «00123».
        cortos = buscar_articulo(productos, codigos.codigo_articulo(lectura.codigo))
        if len(cortos) == 1:
            p = cortos.iloc[0]
            return Resultado(PRODUCTO, lectura.codigo, sku=str(p["sku"]), nombre=str(p["nombre"]))
    if var is None:
        return Resultado(NO_EXISTE, lectura.codigo, mensaje=f"No hay ningún producto con el código {lectura.codigo}.")
    candidatos = buscar_articulo(productos, var.articulo)
    if len(candidatos) != 1:
        msg = (f"Código de balanza del artículo {var.articulo}: ningún producto lo tiene." if candidatos.empty
               else f"El artículo de balanza {var.articulo} está en varios productos.")
        return Resultado(NO_EXISTE, lectura.codigo, mensaje=msg)
    p = candidatos.iloc[0]
    sku, nombre = str(p["sku"]), str(p["nombre"])
    if var.tipo == "peso":
        if not kilo.es_kg(p.get("unidad_venta", "")):
            return Resultado(INVALIDO, lectura.codigo, sku, nombre,
                             mensaje=f"«{nombre}» se vende por unidad, pero el código trae un peso.")
        if var.gramos <= 0:
            return Resultado(INVALIDO, lectura.codigo, sku, nombre, mensaje="El código de balanza trae 0 gramos.")
        return Resultado(PESO, lectura.codigo, sku, nombre, gramos=var.gramos)
    if var.precio <= 0:
        return Resultado(INVALIDO, lectura.codigo, sku, nombre, mensaje="El código de balanza trae precio 0.")
    gramos = 0
    if kilo.es_kg(p.get("unidad_venta", "")):
        try:
            gramos = kilo.gramos_por_precio(var.precio, int(p["precio_venta"]))
        except ValueError as exc:
            return Resultado(INVALIDO, lectura.codigo, sku, nombre, mensaje=str(exc))
        if gramos <= 0:
            return Resultado(INVALIDO, lectura.codigo, sku, nombre, mensaje="El precio de balanza es muy bajo.")
    return Resultado(PRECIO, lectura.codigo, sku, nombre, gramos=gramos, precio=var.precio)


def item_carrito(r: Resultado) -> dict | None:
    """El renglón de carrito (dict para `ItemCarrito`) que corresponde a un resultado; None si hay que preguntar."""
    if r.tipo == PESO:
        return {"sku": r.sku, "modo": kilo.KG, "cantidad": r.gramos}
    if r.tipo == PRECIO:
        if r.gramos:
            return {"sku": r.sku, "modo": kilo.KG, "cantidad": r.gramos, "precio_fijo": r.precio}
        return {"sku": r.sku, "modo": "unidad", "cantidad": 1, "precio_fijo": r.precio}
    return None
