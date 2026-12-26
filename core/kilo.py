"""Venta por peso (por kilo). Módulo puro, igual en SAVA Stock y SAVA Basic.

Reglas (también en el manual):
- Un producto tiene `unidad_venta` = "unidad" (lo de siempre) o "kg".
- En un producto "kg", `precio_venta` y `costo` son pesos POR KILO (int COP).
- La cantidad vendida y el stock de un producto "kg" se guardan en GRAMOS enteros
  (1 kg = 1000 g). Así `stock = Σ movimientos` sigue siendo una suma de enteros.
- Total de una línea = precio por kilo × gramos / 1000, redondeado mitad hacia arriba al peso,
  calculado solo con enteros (sin `float`).
"""
from __future__ import annotations

UNIDAD = "unidad"
KG = "kg"
UNIDADES_VENTA = (UNIDAD, KG)
GRAMOS_POR_KILO = 1000
MAX_GRAMOS = 1_000_000  # 1 tonelada: tope de una línea de venta o de una entrada


def es_kg(unidad_venta: object) -> bool:
    """True si el producto se vende por kilo. Vacío (bases viejas) = por unidad."""
    return str(unidad_venta or "").strip().lower() == KG


def unidad_valida(unidad_venta: object) -> str:
    """Normaliza la unidad de venta; vacío = "unidad". Levanta ValueError si no es una de las dos."""
    u = str(unidad_venta or "").strip().lower() or UNIDAD
    if u not in UNIDADES_VENTA:
        raise ValueError("La unidad de venta debe ser «unidad» o «kg».")
    return u


def _entero(nombre: str, valor: object) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ValueError(f"{nombre} debe ser un número entero.")
    return valor


def dividir_mitad_arriba(numerador: int, divisor: int) -> int:
    """`numerador / divisor` redondeado a entero, mitad hacia arriba (lejos de cero), solo con enteros."""
    _entero("numerador", numerador)
    if _entero("divisor", divisor) <= 0:
        raise ValueError("El divisor debe ser mayor que cero.")
    q, r = divmod(abs(numerador), divisor)
    if 2 * r >= divisor:
        q += 1
    return -q if numerador < 0 else q


def total_por_peso(precio_kilo: int, gramos: int) -> int:
    """Pesos que valen `gramos` a `precio_kilo`: 18.000/kg × 1.250 g = 22.500."""
    _entero("El precio por kilo", precio_kilo)
    _entero("Los gramos", gramos)
    return dividir_mitad_arriba(precio_kilo * gramos, GRAMOS_POR_KILO)


def gramos_por_precio(precio: int, precio_kilo: int) -> int:
    """Gramos que corresponden a un precio de balanza (para descontar el stock): 9.000 a 18.000/kg = 500 g."""
    _entero("El precio", precio)
    if _entero("El precio por kilo", precio_kilo) <= 0:
        raise ValueError("El producto no tiene precio por kilo.")
    return dividir_mitad_arriba(precio * GRAMOS_POR_KILO, precio_kilo)


def validar_gramos(gramos: object) -> int:
    """Gramos de una venta o entrada: entero entre 1 y `MAX_GRAMOS`."""
    g = _entero("Los gramos", gramos)
    if not 1 <= g <= MAX_GRAMOS:
        raise ValueError("El peso debe estar entre 1 g y 1.000 kg.")
    return g


def formato_peso(gramos: object) -> str:
    """Peso para leer: «750 g», «1 kg», «1,25 kg», «12,5 kg» (coma decimal colombiana, sin ceros de sobra)."""
    g = int(gramos)
    signo = "-" if g < 0 else ""
    g = abs(g)
    if g < GRAMOS_POR_KILO:
        return f"{signo}{g} g"
    kilos, resto = divmod(g, GRAMOS_POR_KILO)
    miles = f"{kilos:,}".replace(",", ".")
    decimales = f"{resto:03d}".rstrip("0")
    return f"{signo}{miles},{decimales} kg" if decimales else f"{signo}{miles} kg"


def cantidad_texto(cantidad: object, unidad_venta: object) -> str:
    """Stock o cantidad para mostrar: «2,5 kg» para productos por kilo, «12» para los demás."""
    return formato_peso(cantidad) if es_kg(unidad_venta) else str(int(cantidad))


def valor_a_costo(cantidad: int, costo: int, unidad_venta: object) -> int:
    """Valor de unas existencias a costo: unidades × costo, o gramos × costo por kilo / 1000."""
    return total_por_peso(costo, cantidad) if es_kg(unidad_venta) else cantidad * costo
