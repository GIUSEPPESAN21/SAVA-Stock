"""Códigos de barras: limpieza, dígito de control GS1 y códigos de peso o precio variable.

Módulo puro (sin Streamlit ni red), igual en SAVA Stock y SAVA Basic.

- GTIN: EAN-8 (8 dígitos), UPC-A (12), EAN-13 (13) y GTIN-14 (14). El último dígito es de control
  (módulo 10 de GS1: pesos 3 y 1 alternados desde la derecha).
- Medida variable de GS1 Colombia (balanzas de carnicería, fruver, quesos): EAN-13 que empieza por
  24 o 29 trae el PESO en gramos; por 25, 26 o 27 trae el PRECIO en pesos. Formato:
  ``PP AAAAA VVVVV C`` = 2 dígitos de prefijo + 5 del artículo + 5 de peso (g) o precio (COP) + control.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

FORMATOS = {8: "EAN-8", 12: "UPC-A", 13: "EAN-13", 14: "GTIN-14"}
PREFIJOS_PESO = ("24", "29")
PREFIJOS_PRECIO = ("25", "26", "27")
MAX_LARGO = 40
_SEPARADORES = re.compile(r"[\s\-]+")
_PERMITIDOS = re.compile(r"[^0-9A-Za-z._/]")


@dataclass(frozen=True)
class MedidaVariable:
    """Lo que trae un código de balanza."""

    prefijo: str
    articulo: str  # 5 dígitos: el código del producto en la balanza (PLU)
    tipo: str  # "peso" | "precio"
    gramos: int = 0
    precio: int = 0


@dataclass(frozen=True)
class Lectura:
    """Resultado de leer un código escaneado o escrito."""

    codigo: str
    formato: str  # "EAN-13", "UPC-A", … o "" si no es un GTIN
    valido: bool  # True si es un GTIN con dígito de control correcto
    variable: MedidaVariable | None
    mensaje: str  # explicación para la pantalla cuando algo no cuadra


def normalizar(texto: object) -> str:
    """Deja el código como lo guarda el programa.

    - Si solo trae dígitos (con espacios o guiones de por medio), devuelve solo los dígitos.
    - Si trae letras (Code 128 interno, por ejemplo), quita espacios y caracteres raros y lo deja tal cual.
    """
    if texto is None:
        return ""
    crudo = _SEPARADORES.sub("", str(texto))
    if crudo.isdigit():
        return crudo[:MAX_LARGO]
    return _PERMITIDOS.sub("", crudo)[:MAX_LARGO]


def digito_control(cuerpo: str) -> int:
    """Dígito de control GS1 de `cuerpo` (todos los dígitos menos el último)."""
    if not cuerpo.isdigit():
        raise ValueError("El código debe tener solo dígitos.")
    suma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(cuerpo)))
    return (10 - suma % 10) % 10


def es_gtin_valido(codigo: str) -> bool:
    """True si es EAN-8, UPC-A, EAN-13 o GTIN-14 con el dígito de control correcto."""
    return codigo.isdigit() and len(codigo) in FORMATOS and digito_control(codigo[:-1]) == int(codigo[-1])


def formato(codigo: str) -> str:
    """Nombre del formato por su largo («EAN-13»…) o "" si no es un largo de GTIN."""
    return FORMATOS.get(len(codigo), "") if codigo.isdigit() else ""


def gtin14(codigo: str) -> str:
    """El mismo GTIN con ceros a la izquierda hasta 14 dígitos ("" si no es un GTIN válido).

    Sirve para reconocer que el UPC-A ``012345678905`` y el EAN-13 ``0012345678905`` son el mismo producto.
    """
    return codigo.zfill(14) if es_gtin_valido(codigo) else ""


def medida_variable(codigo: str) -> MedidaVariable | None:
    """Lee un código de balanza GS1 Colombia; None si el código no es de medida variable."""
    if len(codigo) != 13 or not es_gtin_valido(codigo):
        return None
    prefijo, articulo, valor = codigo[:2], codigo[2:7], int(codigo[7:12])
    if prefijo in PREFIJOS_PESO:
        return MedidaVariable(prefijo, articulo, "peso", gramos=valor)
    if prefijo in PREFIJOS_PRECIO:
        return MedidaVariable(prefijo, articulo, "precio", precio=valor)
    return None


def codigo_articulo(codigo: str) -> str:
    """Código de artículo (5 dígitos) con el que se busca un producto de balanza en el catálogo.

    Acepta el código de balanza completo (``2900123012345`` → ``00123``) o el número corto que se
    registró en la balanza (``123`` → ``00123``). Devuelve "" si no aplica.
    """
    codigo = normalizar(codigo)
    var = medida_variable(codigo)
    if var:
        return var.articulo
    if codigo.isdigit() and 1 <= len(codigo) <= 5:
        return codigo.zfill(5)
    return ""


def leer(texto: object) -> Lectura:
    """Limpia y revisa un código escaneado o escrito."""
    codigo = normalizar(texto)
    if not codigo:
        return Lectura("", "", False, None, "Escanee o escriba un código.")
    fmt = formato(codigo)
    if not fmt:
        if codigo.isdigit() and len(codigo) <= 5:
            return Lectura(codigo, "", False, None, "")  # número corto de balanza (PLU)
        return Lectura(codigo, "", False, None, "No es un código EAN/UPC; se usa tal cual.")
    if not es_gtin_valido(codigo):
        return Lectura(codigo, fmt, False, None,
                       f"El {fmt} {codigo} tiene el dígito de control errado: vuelva a escanearlo.")
    return Lectura(codigo, fmt, True, medida_variable(codigo), "")


def con_control(cuerpo: str) -> str:
    """Agrega el dígito de control a `cuerpo` (útil para armar códigos internos y en las pruebas)."""
    return cuerpo + str(digito_control(cuerpo))


def codigo_balanza(prefijo: str, articulo: str, valor: int) -> str:
    """Arma un código de balanza: prefijo (24-29) + artículo (5) + peso o precio (5) + control."""
    if prefijo not in PREFIJOS_PESO + PREFIJOS_PRECIO:
        raise ValueError("El prefijo de balanza debe ser 24, 25, 26, 27 o 29.")
    if not (articulo.isdigit() and len(articulo) <= 5):
        raise ValueError("El artículo debe tener hasta 5 dígitos.")
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= 99999:
        raise ValueError("El peso o precio debe ser un entero entre 0 y 99999.")
    return con_control(f"{prefijo}{articulo.zfill(5)}{valor:05d}")
