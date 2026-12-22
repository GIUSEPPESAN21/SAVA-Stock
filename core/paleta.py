"""Colores de cada negocio: un solo color de marca arma toda la paleta (sin Streamlit).

Con el color acordado con el cliente se calculan los demás tonos, y se oscurece lo necesario para que el texto blanco de los botones
siempre se lea (contraste 4,5 a 1, el mínimo de accesibilidad WCAG AA).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_HEX = re.compile(r"^#[0-9A-F]{6}$")
CONTRASTE_MINIMO = 4.5


@dataclass(frozen=True)
class Paleta:
    primario: str  # botones, pestañas, borde de indicadores
    oscuro: str
    suave: str  # acentos sobre fondo oscuro
    claro: str  # fondos de etiquetas
    tinta: str  # barra lateral y títulos
    medio: str  # mitad del degradado
    gris: str
    linea: str
    fondo: str
    sobre_oscuro: str  # párrafos sobre el degradado

    def css(self) -> str:
        """Variables que usan todas las hojas de estilo del programa."""
        return ":root{" + "".join(f"--sb-{k.replace('_', '-')}:{v};" for k, v in self.__dict__.items()) + "}"


# Portal de pago y web de SAVA: grafito, un solo azul (el oscuro) y verde para los acentos sobre fondo oscuro.
SAVA = Paleta("#1D4ED8", "#1E40AF", "#22C55E", "#F1F4F9", "#0D1117", "#1E232B", "#475569", "#DDE3EC", "#F6F8FB",
              "#E2E8F0")
_AZUL_ANTERIOR = "#2563EB"  # el azul de SAVA hasta dic-2026: un negocio guardado con él sigue siendo «los colores de SAVA»
VINO = Paleta("#8E1B3A", "#6E142C", "#E8B04B", "#FBF1F3", "#1C1417", "#3F1622", "#5A4A4F", "#EFE3E6", "#FDFAFA",
              "#F8E3C4")  # marca ficticia de la demo: vino y oro


def validar_color(color: str) -> str:
    """`#rrggbb` en mayúsculas; vacío = los colores de SAVA."""
    limpio = (color or "").strip().upper()
    if limpio and not _HEX.match(limpio):
        raise ValueError("El color debe tener la forma #RRGGBB, por ejemplo #0F766E.")
    return limpio


def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def mezclar(a: str, b: str, parte_b: float) -> str:
    return "#" + "".join(f"{round(x + (y - x) * parte_b):02X}" for x, y in zip(rgb(a), rgb(b), strict=True))


def _luminancia(color: str) -> float:
    canales = [c / 255 for c in rgb(color)]
    r, g, b = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a: str, b: str) -> float:
    x, y = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def _hasta_leerse(color: str, contra: str, hacia: str) -> str:
    for _ in range(40):
        if contraste(color, contra) >= CONTRASTE_MINIMO:
            break
        color = mezclar(color, hacia, 0.06)
    return color


def de_color(color: str) -> Paleta:
    """Paleta completa a partir del color de marca del cliente. Vacío = la de SAVA."""
    color = validar_color(color)
    if not color or color in (SAVA.primario, _AZUL_ANTERIOR):
        return SAVA
    primario = _hasta_leerse(color, "#FFFFFF", "#000000")
    tinta = mezclar(primario, "#0B0F17", 0.84)
    return Paleta(
        primario=primario,
        oscuro=mezclar(primario, "#000000", 0.24),
        suave=_hasta_leerse(mezclar(color, "#FFFFFF", 0.45), tinta, "#FFFFFF"),
        claro=mezclar(primario, "#FFFFFF", 0.92),
        tinta=tinta,
        medio=mezclar(primario, tinta, 0.6),
        gris=SAVA.gris,
        linea=mezclar(primario, "#E8ECF1", 0.93),
        fondo=mezclar(primario, "#FAFBFC", 0.975),
        sobre_oscuro=mezclar(primario, "#FFFFFF", 0.84),
    )
