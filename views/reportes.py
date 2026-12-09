"""Reportes, gráficos, resumen con IA e informe en PDF."""
from __future__ import annotations

from datetime import date, timedelta

import plotly.express as px
import streamlit as st

from core import analisis, ia, reporte_pdf, schema
from core.timeutil import hora_colombiana, local_date, now_utc
from views.contexto import Ctx, con_pesos, cop, inventario, pedido, secreto
from views.ui import encabezado

_PRIMARIO = "#8E1B3A"
_CFG = {"displayModeBar": False}


def _rango(hoy: date) -> tuple[date, date] | None:
    opciones = ["Hoy", "Últimos 7 días", "Este mes", "Últimos 30 días", "Personalizado"]
    elegido = st.segmented_control("Periodo", opciones, default="Últimos 7 días")
    if elegido == "Hoy":
        return hoy, hoy
    if elegido == "Este mes":
        return hoy.replace(day=1), hoy
    if elegido == "Últimos 30 días":
        return hoy - timedelta(days=29), hoy
    if elegido == "Personalizado":
        r = st.date_input("Fechas", value=(hoy - timedelta(days=13), hoy), max_value=hoy, format="DD/MM/YYYY")
        return tuple(r) if isinstance(r, tuple) and len(r) == 2 else None
    return hoy - timedelta(days=6), hoy


def _barras(df, x, y, titulo, horizontal=False):
    fig = px.bar(df, x=y if horizontal else x, y=x if horizontal else y, orientation="h" if horizontal else "v",
                 title=titulo, color_discrete_sequence=[_PRIMARIO])
    fig.update_layout(margin=dict(l=10, r=10, t=44, b=10), height=360, font=dict(size=15), xaxis_title=None, yaxis_title=None,
                      separators=",.")
    eje = fig.update_xaxes if horizontal else fig.update_yaxes
    eje(tickprefix="$ ", tickformat=",d")
    fig.update_traces(hovertemplate="%{y}: $ %{x:,d}<extra></extra>" if horizontal
                      else "%{x}: $ %{y:,d}<extra></extra>")
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


def _analisis_avanzado(ctx: Ctx, r: dict, hoy: date, desde: date, hasta: date) -> None:
    """Lo que SAVA Stock agrega sobre Basic: comparativo, análisis ABC y productos quietos."""
    st.subheader("Análisis avanzado", anchor=False)
    t1, t2, t3 = st.tabs(["Frente al periodo anterior", "Productos A-B-C", "Productos quietos"])
    with t1:
        ant_desde, ant_hasta = analisis.periodo_anterior(desde, hasta)
        comp = analisis.comparativo(r["k"], r["anterior"])
        comp_txt = comp.assign(**{
            col: [cop(x) if p else f"{int(x):,}".replace(",", ".") for x, p in zip(comp[col], comp["en_pesos"], strict=True)]
            for col in ("actual", "anterior", "diferencia")
        })
        st.dataframe(comp_txt.drop(columns="en_pesos"), hide_index=True, width="stretch",
                     column_config={"indicador": "Indicador", "actual": f"{desde:%d/%m} a {hasta:%d/%m}",
                                    "anterior": f"{ant_desde:%d/%m} a {ant_hasta:%d/%m}",
                                    "diferencia": "Diferencia", "variacion": "Cambio"})
    with t2:
        abc = r["abc"]
        st.caption("Clase A: pocos productos que hacen el 80 % de las ventas; nunca deben faltar. "
                   "Clase C: poco movimiento; revise si vale la pena tenerlos.")
        st.dataframe(con_pesos(analisis.resumen_abc(abc), "ventas"), hide_index=True, width="stretch",
                     column_config={"clase": "Clase", "que_es": "Qué son", "productos": "Productos",
                                    "ventas": "Ventas", "participacion": "Parte de las ventas"})
        st.dataframe(con_pesos(abc, "ventas"), hide_index=True, width="stretch", height=300,
                     column_config={"sku": "Código", "nombre": "Producto", "ventas": "Ventas", "unidades": "Unidades",
                                    "participacion": "Parte", "clase": "Clase"})
    with t3:
        dias = st.segmented_control("Sin ventas en los últimos", [15, 30, 60], default=30,
                                    format_func=lambda d: f"{d} días", key="dias_quietos") or 30
        quietos = ctx.store.memo(
            f"quietos_{hoy}_{dias}",
            lambda: analisis.productos_quietos(inventario(ctx), ctx.store.tabla(schema.VENTAS),
                                               ctx.store.tabla(schema.VENTA_ITEMS), hoy, dias),
        )
        if quietos.empty:
            st.success(f"Todo lo que hay en bodega se vendió en los últimos {dias} días.")
        else:
            st.metric("Plata quieta en bodega (al costo)", cop(int(quietos["valor_costo"].sum())),
                      help=f"{len(quietos)} productos con existencias y sin ventas en {dias} días.")
            st.dataframe(con_pesos(quietos, "valor_costo"), hide_index=True, width="stretch",
                         column_config={"sku": "Código", "nombre": "Producto", "presentacion": "Presentación",
                                        "stock": "Hay", "valor_costo": "Valor al costo",
                                        "ultima_venta": st.column_config.TextColumn("Última venta")})


def render(ctx: Ctx) -> None:
    encabezado("Reportes e IA", "Comparativos, análisis A-B-C, productos quietos y resumen con IA")
    ahora = now_utc()
    hoy = local_date(ahora)
    rango = _rango(hoy)
    if not rango:
        st.info("Elija la fecha final.")
        return
    desde, hasta = rango
    productos = ctx.store.tabla(schema.PRODUCTOS)

    def calcular():
        ventas, items = ctx.store.tabla(schema.VENTAS), ctx.store.tabla(schema.VENTA_ITEMS)
        v, i = analisis.filtrar(ventas, items, desde, hasta)
        v_ant, i_ant = analisis.filtrar(ventas, items, *analisis.periodo_anterior(desde, hasta))
        horas = analisis.por_hora(v)
        dias = analisis.por_dia(v)
        return {
            "k": analisis.kpis(v, i),
            "dias": dias.assign(fecha_local=dias["fecha_local"].map(lambda f: f"{f[8:10]}/{f[5:7]}")),
            "horas": horas,
            "cats": analisis.por_categoria(i, productos),
            "top": analisis.top_productos(i, 10),
            "medios": analisis.por_medio(v),
            "anterior": analisis.kpis(v_ant, i_ant),
            "abc": analisis.clasificacion_abc(i),
        }

    r = ctx.store.memo(f"reporte_{desde}_{hasta}", calcular)
    k, ka = r["k"], r["anterior"]
    c = st.columns([1.35, 1.35, 1, 1])
    c[0].metric("Ventas", cop(k.ventas), delta=analisis.variacion(k.ventas, ka.ventas), border=True,
                help=f"{k.num_ventas} ventas · {k.unidades} unidades")
    c[1].metric("Utilidad bruta", cop(k.utilidad_bruta),
                delta=analisis.variacion(k.utilidad_bruta, ka.utilidad_bruta), border=True,
                help=f"Margen {k.margen}")
    c[2].metric("Ticket promedio", cop(k.ticket_promedio),
                delta=analisis.variacion(k.ticket_promedio, ka.ticket_promedio), border=True)
    c[3].metric("Descuentos dados", cop(k.descuentos), border=True)
    st.caption(f"Margen {k.margen} · {k.num_ventas} ventas · {k.unidades} unidades. Las flechas comparan con los "
               f"{(hasta - desde).days + 1} días anteriores.")

    if k.num_ventas == 0:
        st.info("No hay ventas en este periodo.")
        return

    dias, horas, cats, top, medios = r["dias"], r["horas"], r["cats"], r["top"], r["medios"]
    g1, g2 = st.columns(2)
    if len(dias) > 1:
        g1.plotly_chart(_barras(dias, "fecha_local", "ventas", "Ventas por día"), width="stretch", config=_CFG)
    else:
        g1.plotly_chart(_barras(medios, "medio_pago", "ventas", "Ventas por medio de pago"), width="stretch", config=_CFG)
    horas_txt = horas.assign(hora=horas["hora"].map(lambda h: f"{h:02d}:00"))
    g2.plotly_chart(_barras(horas_txt, "hora", "ventas", "¿A qué hora se vende más?"), width="stretch", config=_CFG)
    g3, g4 = st.columns(2)
    g3.plotly_chart(_barras(cats, "categoria", "ventas", "Ventas por categoría", horizontal=True), width="stretch", config=_CFG)
    g4.plotly_chart(_barras(top, "nombre", "ventas", "Productos más vendidos", horizontal=True), width="stretch", config=_CFG)

    st.subheader("Productos más vendidos", anchor=False)
    st.dataframe(con_pesos(top, "ventas", "utilidad"), hide_index=True, width="stretch",
                 column_config={"sku": "Código", "nombre": "Producto", "unidades": "Unidades", "ventas": "Ventas",
                                "utilidad": "Utilidad"})

    _analisis_avanzado(ctx, r, hoy, desde, hasta)

    ped = pedido(ctx)
    resumen = analisis.resumen_local(k, top, horas, ped, desde, hasta)

    st.subheader("Resumen del periodo", anchor=False)
    clave_ia = secreto("GEMINI_API_KEY")
    clave_cache = f"ia_{desde}_{hasta}_{k.ventas}_{k.num_ventas}"
    if st.button("Generar resumen con IA", icon=":material/auto_awesome:", disabled=not clave_ia,
                 help=None if clave_ia else "Se activa al configurar GEMINI_API_KEY en los secrets."):
        datos = analisis.datos_para_ia(k, top, horas, cats, ped)
        try:
            with st.spinner("La IA está leyendo sus números…"):
                st.session_state[clave_cache] = ia.resumen_gemini(
                    datos, clave_ia, secreto("GEMINI_MODEL", ia.MODELO_POR_DEFECTO)
                )
        except ia.IAError as exc:
            st.warning(f"No se pudo usar la IA ({exc}). Le muestro el resumen automático.")
    texto_ia = st.session_state.get(clave_cache)
    with st.container(border=True):
        if texto_ia:
            st.caption("Resumen generado con IA a partir de sus cifras")
            st.markdown(texto_ia)
        else:
            st.markdown(resumen)

    texto_final = texto_ia or resumen
    negocio = ctx.cfg.get("negocio.nombre", "Mi negocio")
    st.download_button(
        "Descargar informe en PDF",
        lambda: reporte_pdf.generar(negocio, desde, hasta, k, top, cats, medios, ped, texto_final,
                                    hora_colombiana(ahora)),
        f"informe_{desde}_{hasta}.pdf",
        mime="application/pdf",
        type="primary",
        icon=":material/picture_as_pdf:",
    )
