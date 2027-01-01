"""Datos del negocio y preferencias, guardados en la hoja `config`."""
from __future__ import annotations

from core import schema
from core.storage import Store
from core.textos import limpiar

DEFAULTS: dict[str, str] = {
    "negocio.nombre": "Demo SAVA Stock",
    "negocio.ciudad": "Valle del Cauca",
    "negocio.direccion": "Calle de ejemplo # 1-23",
    "negocio.whatsapp": "",
    "negocio.nit": "",
    "recibo.mensaje": "¡Gracias por su compra! El exceso de alcohol es perjudicial para la salud.",
    "venta.verificar_edad": "si",
    "caja.base_inicial": "100000",
}

ETIQUETAS: dict[str, str] = {
    "negocio.nombre": "Nombre del negocio",
    "negocio.ciudad": "Ciudad",
    "negocio.direccion": "Dirección",
    "negocio.whatsapp": "WhatsApp del negocio (con 57)",
    "negocio.nit": "NIT o cédula (opcional)",
    "recibo.mensaje": "Mensaje al pie del recibo",
}

# Clave interna que el programa escribe (no aparece en el formulario).
SOPORTE = "soporte.ultimo_ingreso"


def leer(store: Store) -> dict[str, str]:
    cfg = dict(DEFAULTS)
    df = store.tabla(schema.CONFIG)
    for _, fila in df.iterrows():
        cfg[str(fila["clave"])] = str(fila["valor"])
    return cfg


def anotar_soporte(store: Store, cuando: str) -> None:
    """Deja fecha del último ingreso de SAVA con la clave maestra. Cambia un dato, así que siempre llega a la base
    (y al historial del repositorio de datos), también en los negocios guardados por mes."""
    with store.transaction("Ingreso de soporte SAVA") as tx:
        df = tx.tabla(schema.CONFIG)
        actual = {str(r["clave"]): str(r["valor"]) for _, r in df.iterrows()}
        actual[SOPORTE] = cuando
        tx.reemplazar(schema.CONFIG, _a_df(actual))


def guardar(store: Store, cambios: dict[str, str]) -> None:
    with store.transaction("Actualiza datos del negocio") as tx:
        df = tx.tabla(schema.CONFIG)
        actual = {str(r["clave"]): str(r["valor"]) for _, r in df.iterrows()}
        for clave, valor in cambios.items():
            if clave not in DEFAULTS:
                raise ValueError(f"Clave de configuración desconocida: {clave}")
            actual[clave] = limpiar(valor, 300)
        tx.reemplazar(schema.CONFIG, _a_df(actual))


def _a_df(d: dict[str, str]):
    import pandas as pd

    return pd.DataFrame([{"clave": k, "valor": v} for k, v in sorted(d.items())])
