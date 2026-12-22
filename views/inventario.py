"""Inventario: existencias, qué pedir, entradas, ajustes, productos y carga masiva."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from core import catalogo, demo, schema
from core.inventario import (
    ProductoNuevo,
    ajustar_stock,
    crear_producto,
    crear_productos_lote,
    editar_producto,
    etiqueta,
    registrar_entrada,
)
from core.money import DineroInvalidoError, parse_pesos
from views.contexto import Ctx, cop, ejecutar, inventario, pedido, stock
from views.tarjetas import fila_carga, filas, registros, tarjeta_pedido, tarjeta_producto, tarjetas
from views.ui import encabezado


def _excel(df: pd.DataFrame, hoja: str) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name=hoja, index=False)
    return buf.getvalue()


def _pesos(etiqueta_campo: str, valor: int = 0, key: str | None = None) -> int | None:
    txt = st.text_input(etiqueta_campo, value=str(valor), key=key)
    try:
        return parse_pesos(txt or "0")
    except DineroInvalidoError:
        st.error(f"{etiqueta_campo}: escriba pesos sin decimales.")
        return None


def _selector(ctx: Ctx, key: str, solo_activos: bool = True):
    p = ctx.store.tabla(schema.PRODUCTOS)
    if solo_activos:
        p = p[p["activo"] == 1]
    opciones = {f"{etiqueta(r['nombre'], r['presentacion'])} ({r['sku']})": r["sku"] for _, r in p.iterrows()}
    elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba para buscar…", key=key)
    if not elegido:
        return None
    return p[p["sku"] == opciones[elegido]].iloc[0]


def render(ctx: Ctx) -> None:
    encabezado("Inventario", "Qué hay, qué falta y qué pedir")
    # Pestañas perezosas: solo se arma la que está abierta (más rápido en el celular).
    vistas = {"Existencias": _existencias, "Qué pedir": _pedido, "Entrada de mercancía": _entrada,
              "Ajuste por conteo": _ajuste, "Nuevo producto": _nuevo, "Editar producto": _editar, "Carga masiva": _carga}
    for pestana, pintar in zip(st.tabs(list(vistas), key="inv_tab", on_change="rerun"), vistas.values(), strict=True):
        if pestana.open:
            with pestana:
                pintar(ctx)


def _existencias(ctx: Ctx) -> None:
    inv = inventario(ctx)
    c1, c2, c3, c4 = st.columns([1, 1.4, 1, 1])
    c1.metric("Productos activos", len(inv), border=True)
    c2.metric("Valor del inventario (a costo)", cop(int(inv["valor_costo"].sum())), border=True)
    c3.metric("Bajo el mínimo", int((inv["estado"] == "Bajo mínimo").sum()), border=True)
    c4.metric("Agotados", int((inv["estado"] == "Agotado").sum()), border=True)
    f1, f2, f3 = st.columns([1, 1, 1.4])
    cats = f1.multiselect("Categoría", sorted(inv["categoria"].unique()), placeholder="Todas")
    estados = f2.multiselect("Estado", ["OK", "Bajo mínimo", "Agotado"], placeholder="Todos")
    texto = f3.text_input("Buscar", placeholder="Nombre o código")
    vista = inv
    if cats:
        vista = vista[vista["categoria"].isin(cats)]
    if estados:
        vista = vista[vista["estado"].isin(estados)]
    if texto:
        t = texto.lower()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False) | (vista["codigo_barras"] == texto)
                      | (vista["sku"].str.lower() == t)]
    cols = ["sku", "nombre", "presentacion", "categoria", "stock", "stock_minimo", "estado", "precio_venta",
            "precio_paquete", "costo", "margen_pct", "valor_costo", "codigo_barras"]
    if vista.empty:
        st.info("Ningún producto coincide con la búsqueda.")
    else:
        tarjetas(registros(vista), lambda r: tarjeta_producto(r, cop), "existencias")
    st.download_button("Descargar inventario en Excel", lambda: _excel(vista[cols], "inventario"), "inventario.xlsx",
                       icon=":material/download:")


def _pedido(ctx: Ctx) -> None:
    st.caption("Sugerido = stock mínimo + venta diaria promedio de los últimos 14 días × 7 días de cobertura, "
               "menos lo que hay.")
    ped = pedido(ctx)
    if ped.empty:
        st.success("No hay nada que pedir por ahora.")
        return
    st.metric("Costo aproximado del pedido", cop(int(ped["costo_estimado"].sum())))
    tarjetas(registros(ped), lambda r: tarjeta_pedido(r, cop), "pedido")
    st.download_button("Descargar pedido en Excel", lambda: _excel(ped, "pedido"), "pedido_sugerido.xlsx",
                       icon=":material/download:")


def _entrada(ctx: Ctx) -> None:
    st.caption("Registre lo que llega del proveedor. El costo promedio se actualiza solo.")
    p = _selector(ctx, "sel_entrada")
    if p is None:
        return
    upp = int(p["unidades_paquete"])
    hay = stock(ctx).get(p["sku"], 0)
    st.caption(f"Hay {hay} unidades · costo actual {cop(p['costo'])} por unidad")
    with st.form("form_entrada", clear_on_submit=True):
        c1, c2 = st.columns(2)
        modo = c1.radio("Llega por", ["Unidades", f"Paquetes de {upp}"] if upp > 1 else ["Unidades"], horizontal=True)
        cant = c2.number_input("Cantidad", min_value=1, max_value=10000, value=1, step=1)
        costo_txt = st.text_input("Costo por unidad (según la factura del proveedor)", value=str(int(p["costo"])))
        nota = st.text_input("Proveedor o número de factura (opcional)")
        if st.form_submit_button("Registrar entrada", type="primary"):
            try:
                costo = parse_pesos(costo_txt)
            except DineroInvalidoError:
                st.error("El costo debe ser en pesos sin decimales.")
                return
            unidades = int(cant) * (upp if modo.startswith("Paquetes") else 1)
            if ejecutar(lambda: registrar_entrada(ctx.store, p["sku"], unidades, costo, nota) or True,
                        f"Entraron {unidades} unidades"):
                st.rerun()


def _ajuste(ctx: Ctx) -> None:
    st.caption("Use esto cuando el conteo físico no coincide: botella rota, merma, consumo o error.")
    p = _selector(ctx, "sel_ajuste")
    if p is None:
        return
    hay = stock(ctx).get(p["sku"], 0)
    with st.form("form_ajuste", clear_on_submit=True):
        st.markdown(f"El sistema dice que hay **{hay}**.")
        contado = st.number_input("¿Cuántas hay en realidad?", min_value=0, max_value=100000, value=int(max(hay, 0)))
        motivo = st.text_input("Motivo", placeholder="Ej.: botella rota al descargar")
        if st.form_submit_button("Guardar ajuste", type="primary"):
            dif = ejecutar(lambda: ajustar_stock(ctx.store, p["sku"], int(contado), motivo))
            if dif is not None:
                st.toast(f"Ajuste guardado ({dif:+d} unidades)")
                st.rerun()


def _categorias(ctx: Ctx) -> list[str]:
    """Las de un estanco solo si el negocio lo es; siempre las que ya usa (y puede escribir una nueva)."""
    usadas = {str(c) for c in ctx.store.tabla(schema.PRODUCTOS)["categoria"] if str(c).strip()}
    sugeridas = schema.CATEGORIAS if ctx.perfil == demo.PERFIL_ESTANCO else schema.CATEGORIAS_GENERALES
    return sorted(set(sugeridas) | usadas | {"Otros"}, key=lambda c: (c == "Otros", c))


def _form_producto(ctx: Ctx, prefijo: str, base: dict | None = None) -> dict | None:
    b = base or {}
    c1, c2 = st.columns(2)
    nombre = c1.text_input("Nombre / marca", value=b.get("nombre", ""), key=f"{prefijo}_nombre",
                           placeholder="Nombre del producto")
    presentacion = c2.text_input("Presentación", value=b.get("presentacion", ""), key=f"{prefijo}_pres",
                                 placeholder="Botella 750 ml, bolsa 500 g, talla M…")
    cats = _categorias(ctx)
    cat_actual = b.get("categoria", "Otros")
    categoria = c1.selectbox("Categoría (elija o escriba una nueva)", cats,
                             index=cats.index(cat_actual) if cat_actual in cats else len(cats) - 1,
                             accept_new_options=True,
                             key=f"{prefijo}_cat")
    codigo = c2.text_input("Código de barras (escanee o escriba)", value=b.get("codigo_barras", ""),
                           key=f"{prefijo}_cod")
    c3, c4, c5 = st.columns(3)
    with c3:
        precio = _pesos("Precio de venta por unidad", int(b.get("precio_venta", 0)), key=f"{prefijo}_precio")
    with c4:
        costo = _pesos("Costo por unidad", int(b.get("costo", 0)), key=f"{prefijo}_costo")
    minimo = c5.number_input("Stock mínimo", min_value=0, max_value=10000, value=int(b.get("stock_minimo", 0)),
                             key=f"{prefijo}_min")
    c6, c7 = st.columns(2)
    upp = c6.number_input("Unidades por paquete (1 = no se vende por paquete)", min_value=1, max_value=100,
                          value=int(b.get("unidades_paquete", 1)), key=f"{prefijo}_upp",
                          help="Six-pack = 6, canasta = 30, paca = 24…")
    with c7:
        precio_paq = _pesos("Precio del paquete", int(b.get("precio_paquete", 0)), key=f"{prefijo}_ppaq")
    if None in (precio, costo, precio_paq):
        return None
    if precio and costo and costo >= precio:
        st.warning("El costo es igual o mayor que el precio de venta: revise.")
    return {
        "nombre": nombre,
        "presentacion": presentacion,
        "categoria": categoria or "Otros",
        "codigo_barras": codigo,
        "precio_venta": precio,
        "costo": costo,
        "stock_minimo": int(minimo),
        "unidades_paquete": int(upp),
        "precio_paquete": precio_paq,
    }


def _nuevo(ctx: Ctx) -> None:
    datos = _form_producto(ctx, "nuevo")
    stock_inicial = st.number_input("Stock inicial (unidades)", min_value=0, max_value=100000, value=0)
    if datos is not None and st.button("Crear producto", type="primary"):
        sku = ejecutar(lambda: crear_producto(ctx.store, ProductoNuevo(**datos, stock_inicial=int(stock_inicial))))
        if sku:
            st.success(f"Producto creado con código {sku}.")
            for k in list(st.session_state):
                if str(k).startswith("nuevo_"):
                    del st.session_state[k]


def _editar(ctx: Ctx) -> None:
    p = _selector(ctx, "sel_editar", solo_activos=False)
    if p is None:
        return
    datos = _form_producto(ctx, f"ed_{p['sku']}", p.to_dict())
    activo = st.toggle("Producto activo (se puede vender)", value=int(p["activo"]) == 1, key=f"act_{p['sku']}")
    if datos is not None and st.button("Guardar cambios", type="primary"):
        datos["activo"] = 1 if activo else 0
        if ejecutar(lambda: editar_producto(ctx.store, p["sku"], datos) or True, "Producto actualizado"):
            st.rerun()


def _carga(ctx: Ctx) -> None:
    st.markdown(
        "Para cargar el inventario real: descargue la plantilla con el **catálogo base de un estanco** "
        f"({len(catalogo.leer_catalogo_base())} productos), borre lo que no venden, agregue lo que falte y "
        "llene precio, costo y stock. Luego súbala aquí."
    )
    st.download_button("Descargar plantilla con catálogo base",
                       lambda: _excel(catalogo.plantilla_carga(), "productos"),
                       "plantilla_inventario_estanco.xlsx", icon=":material/download:")
    archivo = st.file_uploader("Subir plantilla llena (.xlsx)", type=["xlsx"])
    if not archivo:
        return
    try:
        df = pd.read_excel(archivo, dtype=object)
    except Exception:  # noqa: BLE001 - archivo del usuario
        st.error("No pude leer el archivo. Verifique que sea la plantilla en formato .xlsx.")
        return
    listos, errores = catalogo.validar_carga(df)
    st.markdown(f"**{len(listos)}** productos listos para cargar · **{len(errores)}** con errores.")
    for e in errores[:20]:
        st.warning(e)
    if listos:
        filas(listos[:30], lambda f: fila_carga(f, cop))
        if len(listos) > 30:
            st.caption(f"Se muestran 30 de {len(listos)}; se cargan todos.")
        if st.button(f"Cargar {len(listos)} productos", type="primary"):
            skus = ejecutar(lambda: crear_productos_lote(ctx.store, [ProductoNuevo(**f) for f in listos]))
            if skus:
                st.success(f"Se cargaron {len(skus)} productos.")
