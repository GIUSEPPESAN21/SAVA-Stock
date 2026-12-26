"""Leer un código de barras de una FOTO (plan B cuando la cámara en vivo no abre).

Usa `zxing-cpp` (Apache-2.0), que se instala desde ruedas ya compiladas (sin IA, sin internet).
La foto solo se lee en memoria y se descarta: nunca se guarda en la base ni en el repositorio.
"""
from __future__ import annotations

import io

from core.codigos import normalizar

MAX_BYTES = 8 * 1024 * 1024  # una foto de celular comprimida cabe de sobra
MAX_LADO = 2000  # se achica antes de leer: más rápido y suficiente para un código de barras


def disponible() -> bool:
    try:
        import zxingcpp  # noqa: F401
    except ImportError:  # pragma: no cover - depende de la instalación
        return False
    return True


def leer_foto(datos: bytes) -> list[str]:
    """Códigos 1D (EAN/UPC/Code 128) que se ven en la foto, sin repetir. Lista vacía si no hay o no se puede leer."""
    if not datos or len(datos) > MAX_BYTES:
        return []
    try:
        import zxingcpp
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(datos)) as img:
            img = ImageOps.exif_transpose(img).convert("L")
            img.thumbnail((MAX_LADO, MAX_LADO))
            f = zxingcpp.BarcodeFormat
            formatos = (f.EAN13, f.EAN8, f.UPCA, f.UPCE, f.Code128)
            resultados = zxingcpp.read_barcodes(img, formats=formatos)
    except Exception:  # noqa: BLE001 - foto dañada o formato raro: se informa como «no se leyó»
        return []
    vistos: list[str] = []
    for r in resultados:
        codigo = normalizar(r.text)
        if codigo and codigo not in vistos:
            vistos.append(codigo)
    return vistos
