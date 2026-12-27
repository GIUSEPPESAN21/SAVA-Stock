"""Avisos cortos que confirman que algo quedó guardado («Cambio guardado»). Sin Streamlit.

Las pantallas no muestran el aviso en el momento: lo dejan en una cola de la sesión y el programa lo muestra al
final de la recarga. Así el aviso no se pierde cuando la pantalla se recarga sola justo después de guardar
(`st.rerun`), y nunca sale dos veces.

También dice cuándo cambió la conexión con la nube (se cayó o volvió), para avisarlo una sola vez.
"""
from __future__ import annotations

GUARDADO = "Cambio guardado"
MAXIMO_EN_COLA = 3  # nunca una lluvia de avisos: se muestran los últimos
_LARGO_MAXIMO = 120

# Estados de la conexión con la nube, del indicador de la barra lateral.
OK, PENDIENTE, SIN_CONEXION, CONFLICTO = "ok", "pendiente", "sin_conexion", "conflicto"

SE_CAYO = "Sin conexión con la nube. Sus cambios quedan en el programa y se suben solos cuando vuelva internet."
VOLVIO = "Conexión recuperada: todo guardado en la nube"


def texto_guardado(detalle: str | None = None) -> str:
    """«Cambio guardado» o «Cambio guardado · Venta registrada» (en una sola línea y corta)."""
    limpio = " ".join(str(detalle or "").split())
    if not limpio or limpio.lower().rstrip(".") == GUARDADO.lower():
        return GUARDADO
    return f"{GUARDADO} · {limpio}"[:_LARGO_MAXIMO]


def agregar(cola: list[str] | None, texto: str) -> list[str]:
    """Cola nueva con `texto` al final, sin repetir el mismo aviso y con máximo `MAXIMO_EN_COLA`."""
    limpio = " ".join(str(texto or "").split())[:_LARGO_MAXIMO]
    nueva = [t for t in (cola or []) if t != limpio]
    if limpio.startswith(GUARDADO + " ·"):  # el aviso con detalle reemplaza al «Cambio guardado» solo
        nueva = [t for t in nueva if t != GUARDADO]
    if limpio:
        nueva.append(limpio)
    return nueva[-MAXIMO_EN_COLA:]


def estado_conexion(pendiente: bool, error: str | None, en_conflicto: bool) -> str:
    if en_conflicto:
        return CONFLICTO
    if error:
        return SIN_CONEXION
    return PENDIENTE if pendiente else OK


def aviso_de_cambio(antes: str | None, ahora: str) -> str | None:
    """Aviso para mostrar una sola vez cuando la conexión cambia; None si no hay nada que decir.

    El conflicto no lleva aviso aquí porque el indicador ya lo muestra fijo y pide ir a Ajustes.
    """
    if antes is None or antes == ahora:
        return None
    if ahora == SIN_CONEXION:
        return SE_CAYO
    if antes == SIN_CONEXION and ahora == OK:
        return VOLVIO
    return None
