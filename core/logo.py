"""Logo de un negocio: se revisa, se achica y se vuelve a guardar como PNG limpio (sin Streamlit)."""
from __future__ import annotations

import hashlib
import io
import warnings

from PIL import Image

PESO_MAXIMO = 3 * 1024 * 1024
TAMANO = (480, 240)  # ancho y alto máximos
_FORMATOS = ("PNG", "JPEG", "WEBP")


class LogoError(ValueError):
    """Archivo que no sirve como logo (mensaje listo para mostrar)."""


def preparar(data: bytes) -> bytes:
    """PNG de máximo 480×240. Volver a dibujarlo quita cualquier cosa escondida en el archivo original."""
    if len(data) > PESO_MAXIMO:
        raise LogoError("El logo pesa más de 3 MB. Use una imagen más liviana.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(data), formats=_FORMATOS).convert("RGBA")
    except Exception as exc:
        raise LogoError("No pude leer el logo. Use una imagen PNG, JPG o WebP.") from exc
    img.thumbnail(TAMANO, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def version(png: bytes) -> str:
    return hashlib.sha256(png).hexdigest()[:16]
