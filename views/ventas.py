"""Historial de ventas, detalle, recibo y anulación."""
from __future__ import annotations

import io
from datetime import timedelta

import pandas as pd
import streamlit as st

from core import analisis, schema
from core.timeutil import local_date, now_utc
from core.ventas import anular_venta, enlace_whatsapp, recibo_texto
from views.contexto import Ctx, cop, ejecutar
from views.tarjetas import fila_item, filas, html_tarjeta, lista_ventas, registros, tarjeta_venta
from views.ui import encabezado


def render(ctx: Ctx) -> None:
    encabezado("Ventas", "Historial, recibos, anulaciones y Excel")
    hoy = local_date(now_utc())
    c1, c2, c3 = st.columns([1.1, 0.9, 1.25])
    rango = c1.date_input("Fechas", value=(hoy - timedelta(days=6), hoy), max_value=hoy, format="DD/MM/YYYY")
    if not isinstance(rango, tuple) or len(rango) != 2:
        st.info("Elija la fecha final.")
        return
    desde, hasta = rango
    medios = c2.multiselect("Medio de pago", schema.MEDIOS_PAGO, placeholder="Todos")
    estado = c3.segmented_control("Estado", ["Activas", "Anuladas", "Todas"], default="Activas")

    ventas = ctx.store.tabla(schema.VENTAS)
    v = ventas[(ventas["fecha_local"] >= desde.isoformat()) & (ventas["fecha_local"] <= hasta.isoformat())]
    if medios:
        v = v[v["medio_pago"].isin(medios)]
    if estado == "Activas":
        v = v[v["estado"] == "activa"]
    elif estado == "Anuladas":
        v = v[v["estado"] == "anulada"]
    v = v.sort_values("id", ascending=False)

    activas = v[v["estado"] == "activa"]
    m1, m2, m3 = st.columns(3)
    m1.metric("Total", cop(int(activas["total"].sum())), border=True)
    m2.metric("Ventas", len(activas), border=True)
    m3.metric("Descuentos", cop(int(activas["descuento"].sum())), border=True)

    def _excel() -> bytes:
        detalle = analisis.detalle_ventas(activas, ctx.store.tabla(schema.VENTA_ITEMS))
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            detalle.to_excel(xw, sheet_name="ventas", index=False)
        return buf.getvalue()

    st.download_button("Descargar ventas en Excel", _excel, f"ventas_{desde}_{hasta}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       icon=":material/table_view:", disabled=activas.empty,
                       help="Una fila por producto vendido, con fecha, hora, medio de pago y utilidad.")

    if v.empty:
        st.info("No hay ventas con esos filtros.")
        return
    st.caption("Toque «Ver» en una venta para ver el detalle, reenviar el recibo o anularla.")
    lista_ventas(registros(v), cop, lambda venta: _detalle(ctx, venta))


@st.dialog("Detalle de la venta", width="medium")
def _detalle(ctx: Ctx, venta: dict) -> None:
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    items = items[items["venta_id"] == venta["id"]]
    st.markdown(html_tarjeta(tarjeta_venta(venta, cop), plana=True), unsafe_allow_html=True)
    filas(registros(items), lambda i: fila_item(i, cop))
    st.link_button("Reenviar recibo por WhatsApp", enlace_whatsapp(recibo_texto(venta, items, ctx.cfg)),
                   icon=":material/send:", width="stretch")
    if venta["estado"] == "anulada":
        st.error(f"Anulada. Motivo: {venta['motivo_anulacion']}")
        return
    with st.form(f"anular_{venta['id']}"):
        st.markdown("**Anular venta** (devuelve los productos al inventario)")
        motivo = st.text_input("Motivo", placeholder="Ej.: se registró dos veces")
        if st.form_submit_button("Anular", type="primary"):
            if ejecutar(lambda: anular_venta(ctx.store, int(venta["id"]), motivo) or True, "Venta anulada"):
                st.rerun()
