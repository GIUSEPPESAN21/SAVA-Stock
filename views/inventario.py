"""Inventario: existencias, qué pedir, entradas, ajustes, productos y carga masiva."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from core import catalogo, codigos, demo, escaneo, kilo, openfoodfacts, schema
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
from views.avisos import avisar
from views.contexto import Ctx, cop, ejecutar, inventario, pedido, stock
from views.escaner import cliente_off, escaner
from views.tarjetas import fila_carga, filas, registros, tarjeta_pedido, tarjeta_producto, tarjetas
from views.ui import encabezado

USER_AGENT_OFF = "SAVA-Stock/1.0 (soporte SAVA Software)"  # sin datos personales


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
    _elegir_con_camara(p, opciones, key, ctx.paleta)
    elegido = st.selectbox("Producto", list(opciones), index=None, placeholder="Escriba o escanee para buscar…",
                           key=key)
    if not elegido:
        return None
    return p[p["sku"] == opciones[elegido]].iloc[0]


def _elegir_con_camara(productos, opciones: dict[str, str], key: str, paleta) -> None:
    """Escanear el código con el celular elige el producto en la lista de abajo (sin buscarlo a mano)."""
    if not st.toggle("Escanear con la cámara del celular", key=f"{key}_camara"):
        return
    leido = escaner(key, paleta, texto_boton="📷 Escanear producto")
    if not leido:
        return
    encontrados = escaneo.buscar_codigo(productos, leido, solo_activos=False)
    if len(encontrados) != 1:
        st.warning(f"El código {leido} {'está en varios productos' if len(encontrados) else 'no está en ningún producto'}."
                   " Búsquelo por nombre o créelo en «Crear con código de barras».", icon=":material/barcode_reader:")
        return
    sku = str(encontrados.iloc[0]["sku"])
    etiqueta_elegida = next((e for e, v in opciones.items() if v == sku), None)
    if etiqueta_elegida:
        st.session_state[key] = etiqueta_elegida  # antes de dibujar la lista: queda elegido al instante


def render(ctx: Ctx) -> None:
    encabezado("Inventario", "Qué hay, qué falta y qué pedir")
    # Pestañas perezosas: solo se arma la que está abierta (más rápido en el celular).
    vistas = {"Existencias": _existencias, "Crear con código de barras": _con_codigo, "Qué pedir": _pedido, "Entrada de mercancía": _entrada,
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
    if st.toggle("Buscar escaneando con la cámara del celular", key="inv_buscar_camara"):
        leido = escaner("inv_buscar", ctx.paleta, foto=False, texto_boton="📷 Escanear para buscar")
        if leido:
            st.session_state["inv_buscar"] = leido
    texto = f3.text_input("Buscar", placeholder="Nombre o código", key="inv_buscar")
    vista = inv
    if cats:
        vista = vista[vista["categoria"].isin(cats)]
    if estados:
        vista = vista[vista["estado"].isin(estados)]
    if texto:
        t = texto.lower()
        mismo_codigo = set(escaneo.buscar_codigo(vista, texto, solo_activos=False)["sku"]) if "activo" in vista else set()
        vista = vista[vista["nombre"].str.lower().str.contains(t, regex=False) | (vista["codigo_barras"] == texto)
                      | (vista["sku"].str.lower() == t) | vista["sku"].isin(mismo_codigo)]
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
    por_kilo = kilo.es_kg(p["unidad_venta"])
    if por_kilo:
        st.caption(f"Hay {kilo.formato_peso(hay)} · costo actual {cop(p['costo'])} por kilo")
    else:
        st.caption(f"Hay {hay} unidades · costo actual {cop(p['costo'])} por unidad")
    with st.form("form_entrada", clear_on_submit=True):
        c1, c2 = st.columns(2)
        if por_kilo:
            modo = "Gramos"
            cant = c1.number_input("Gramos que llegan (1 kg = 1000 g)", min_value=1, max_value=kilo.MAX_GRAMOS,
                                   value=1000, step=50)
        else:
            modo = c1.radio("Llega por", ["Unidades", f"Paquetes de {upp}"] if upp > 1 else ["Unidades"],
                            horizontal=True)
            cant = c2.number_input("Cantidad", min_value=1, max_value=10000, value=1, step=1)
        costo_txt = st.text_input("Costo por kilo (según la factura del proveedor)" if por_kilo else
                                  "Costo por unidad (según la factura del proveedor)", value=str(int(p["costo"])))
        nota = st.text_input("Proveedor o número de factura (opcional)")
        if st.form_submit_button("Registrar entrada", type="primary"):
            try:
                costo = parse_pesos(costo_txt)
            except DineroInvalidoError:
                st.error("El costo debe ser en pesos sin decimales.")
                return
            unidades = int(cant) * (upp if modo.startswith("Paquetes") else 1)
            texto = kilo.formato_peso(unidades) if por_kilo else f"{unidades} unidades"
            if ejecutar(lambda: registrar_entrada(ctx.store, p["sku"], unidades, costo, nota) or True,
                        f"Entraron {texto}"):
                st.rerun()


def _ajuste(ctx: Ctx) -> None:
    st.caption("Use esto cuando el conteo físico no coincide: botella rota, merma, consumo o error.")
    p = _selector(ctx, "sel_ajuste")
    if p is None:
        return
    hay = stock(ctx).get(p["sku"], 0)
    por_kilo = kilo.es_kg(p["unidad_venta"])
    with st.form("form_ajuste", clear_on_submit=True):
        st.markdown(f"El sistema dice que hay **{kilo.cantidad_texto(hay, p['unidad_venta'])}**.")
        contado = st.number_input("¿Cuántos gramos hay en realidad? (1 kg = 1000 g)" if por_kilo else
                                  "¿Cuántas hay en realidad?", min_value=0,
                                  max_value=kilo.MAX_GRAMOS if por_kilo else 100000, value=int(max(hay, 0)))
        motivo = st.text_input("Motivo", placeholder="Ej.: botella rota al descargar")
        if st.form_submit_button("Guardar ajuste", type="primary"):
            dif = ejecutar(lambda: ajustar_stock(ctx.store, p["sku"], int(contado), motivo))
            if dif is not None:
                avisar(f"Ajuste guardado ({kilo.formato_peso(dif) if por_kilo else f'{dif:+d} unidades'})")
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
    por_kilo = _unidad_venta(prefijo, b)
    c3, c4, c5 = st.columns(3)
    with c3:
        precio = _pesos("Precio por kilo" if por_kilo else "Precio de venta por unidad", int(b.get("precio_venta", 0)),
                        key=f"{prefijo}_precio")
    with c4:
        costo = _pesos("Costo por kilo" if por_kilo else "Costo por unidad", int(b.get("costo", 0)),
                       key=f"{prefijo}_costo")
    minimo = c5.number_input("Stock mínimo en gramos" if por_kilo else "Stock mínimo", min_value=0,
                             max_value=kilo.MAX_GRAMOS if por_kilo else 10000, value=int(b.get("stock_minimo", 0)),
                             key=f"{prefijo}_min")
    if por_kilo:
        upp, precio_paq = 1, 0
    else:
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
        "unidad_venta": kilo.KG if por_kilo else kilo.UNIDAD,
    }


_OPCIONES_UNIDAD = {"Por unidad": kilo.UNIDAD, "Por kilo (en la balanza)": kilo.KG}


def _unidad_venta(prefijo: str, b: dict) -> bool:
    """Elige cómo se vende. Devuelve True si es por kilo (precio y costo por kilo, stock en gramos)."""
    actual = "Por kilo (en la balanza)" if kilo.es_kg(b.get("unidad_venta", "")) else "Por unidad"
    elegido = st.radio("Se vende", list(_OPCIONES_UNIDAD), index=list(_OPCIONES_UNIDAD).index(actual), horizontal=True,
                       key=f"{prefijo}_unidad",
                       help="Por kilo: queso, carne, fruta, granos a granel. El precio es por kilo y el stock se lleva "
                            "en gramos (1 kg = 1000 g).")
    return _OPCIONES_UNIDAD[elegido] == kilo.KG


def _stock_inicial(datos: dict | None, key: str) -> int:
    if datos is not None and datos["unidad_venta"] == kilo.KG:
        return int(st.number_input("Stock inicial en gramos (1 kg = 1000 g)", min_value=0, max_value=kilo.MAX_GRAMOS,
                                   value=0, step=100, key=key))
    return int(st.number_input("Stock inicial (unidades)", min_value=0, max_value=100000, value=0, key=key))


def _nuevo(ctx: Ctx) -> None:
    datos = _form_producto(ctx, "nuevo")
    stock_inicial = _stock_inicial(datos, "nuevo_stock_inicial")
    if datos is not None and st.button("Crear producto", type="primary"):
        sku = ejecutar(lambda: crear_producto(ctx.store, ProductoNuevo(**datos, stock_inicial=int(stock_inicial))))
        if sku:
            st.success(f"Producto creado con código {sku}.")
            for k in list(st.session_state):
                if str(k).startswith("nuevo_"):
                    del st.session_state[k]


def _etiqueta_selector(r) -> str:
    return f"{etiqueta(r['nombre'], r['presentacion'])} ({r['sku']})"


def _abrir_para_editar(r) -> None:
    st.session_state["inv_tab"] = "Editar producto"
    st.session_state["sel_editar"] = _etiqueta_selector(r)


def _sugerencia_off(ctx: Ctx, codigo: str) -> openfoodfacts.Consulta:
    """Consulta Open Food Facts UNA vez por código y sesión (y el cliente guarda la respuesta para todo el servidor)."""
    clave = f"cb_off_{codigo}"
    if clave not in st.session_state:
        with st.spinner("Buscando el nombre en Open Food Facts…"):
            st.session_state[clave] = cliente_off(USER_AGENT_OFF).consultar(codigo)
    return st.session_state[clave]


def _mostrar_sugerencia(res: openfoodfacts.Consulta) -> None:
    p = res.producto
    if p is None:
        st.info(res.mensaje or "Sin sugerencia: escriba los datos.", icon=":material/edit:")
        return
    with st.container(border=True):
        c1, c2 = st.columns([1, 4], vertical_alignment="center")
        if p.imagen:
            c1.image(p.imagen, width=80)  # se muestra desde Open Food Facts (https); no se guarda
        c2.markdown("**Sugerencia de Open Food Facts** (revísela antes de guardar)")
        c2.text(" · ".join(x for x in (p.nombre, p.marca, p.cantidad) if x))
        c2.caption(f"[{openfoodfacts.CREDITO}]({openfoodfacts.FUENTE}) · fotos CC BY-SA")


def _con_codigo(ctx: Ctx) -> None:
    st.caption("Escanee el producto con la cámara o escriba el código. Si ya existe, lo abro; si no, busco el nombre "
               "en Open Food Facts y usted completa precio, costo y stock.")
    leido = escaner("inv_crear", ctx.paleta)
    if leido:
        st.session_state["cb_codigo"] = leido
    escrito = st.text_input("Código de barras", key="cb_codigo", placeholder="Escanee o escriba: 7702004003508",
                            icon=":material/barcode:")
    lectura = codigos.leer(escrito)
    if not lectura.codigo:
        return
    if lectura.mensaje:
        (st.warning if lectura.formato else st.info)(lectura.mensaje)
    if lectura.formato and not lectura.valido:
        return
    codigo = lectura.codigo
    productos = ctx.store.tabla(schema.PRODUCTOS)
    existentes = escaneo.buscar_codigo(productos, codigo, solo_activos=False)
    if existentes.empty and lectura.variable:
        existentes = escaneo.buscar_articulo(productos, lectura.variable.articulo)
    if not existentes.empty:
        r = existentes.iloc[0]
        st.success(f"Este código ya es de «{etiqueta(r['nombre'], r['presentacion'])}» ({r['sku']}).",
                   icon=":material/inventory_2:")
        st.button("Abrir el producto para editarlo", type="primary", on_click=_abrir_para_editar, args=(r,),
                  icon=":material/edit:")
        return
    base = {"codigo_barras": codigo}
    if lectura.variable:
        st.info("Es un código de balanza: el producto se crea con el código del artículo "
                f"{lectura.variable.articulo} y se vende por kilo.")
        base.update(codigo_barras=lectura.variable.articulo, unidad_venta=kilo.KG)
    elif lectura.formato:
        res = _sugerencia_off(ctx, codigo)
        _mostrar_sugerencia(res)
        if res.producto:
            base.update(nombre=openfoodfacts.nombre_sugerido(res.producto), presentacion=res.producto.cantidad,
                        categoria=openfoodfacts.categoria_sugerida(res.producto.categorias, _categorias(ctx)) or "Otros")
    prefijo = f"cb_{codigo}"
    datos = _form_producto(ctx, prefijo, base)
    stock_inicial = _stock_inicial(datos, f"{prefijo}_stock_inicial")
    if datos is not None and st.button("Crear producto", type="primary", key=f"{prefijo}_crear"):
        sku = ejecutar(lambda: crear_producto(ctx.store, ProductoNuevo(**datos, stock_inicial=stock_inicial)))
        if sku:
            st.success(f"Producto creado con código {sku}.")
            for k in list(st.session_state):
                if str(k).startswith("cb_"):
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
