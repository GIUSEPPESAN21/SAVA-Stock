"""Vender: venta rápida con escáner, por unidad o por paquete.

Toda la pantalla corre dentro de un `st.fragment`: tocar un botón solo
vuelve a dibujar esta pantalla (no el menú ni el resto de la app), y los
cálculos pesados se guardan por versión de la base (`store.memo`).
"""
from __future__ import annotations

from datetime import timedelta

import streamlit as st

from core import analisis, codigos, escaneo, kilo, schema
from core.inventario import buscar
from core.money import DineroInvalidoError, parse_pesos
from core.timeutil import local_date, now_utc
from core.ventas import (
    ItemCarrito,
    VentaError,
    cantidad_de,
    cotizar,
    enlace_whatsapp,
    faltantes,
    recibo_texto,
    registrar_venta,
)
from views.avisos import mostrar
from views.contexto import Ctx, cop, ejecutar, productos_activos, stock
from views.escaner import escaner
from views.ui import encabezado

_CARRO = "carrito"


def _carrito() -> list[dict]:
    return st.session_state.setdefault(_CARRO, [])


def _agregar(sku: str, modo: str, cantidad: int = 1, precio_fijo: int = 0) -> None:
    carro = _carrito()
    if modo == kilo.KG or precio_fijo:
        # Cada pesada (o código de balanza con precio) es su propio renglón: no se suma con otro.
        item = {"sku": sku, "modo": modo, "cantidad": cantidad}
        if precio_fijo:
            item["precio_fijo"] = precio_fijo
        carro.append(item)
        return
    for it in carro:
        if it["sku"] == sku and it["modo"] == modo and not it.get("precio_fijo"):
            it["cantidad"] += cantidad
            return
    carro.append({"sku": sku, "modo": modo, "cantidad": cantidad})


def _fijo(it: dict) -> bool:
    """Renglones que no se cambian con + y −: pesadas y códigos de balanza con precio."""
    return it["modo"] == kilo.KG or bool(it.get("precio_fijo"))


def _quitar(k: int) -> None:
    carro = _carrito()
    if 0 <= k < len(carro):
        carro.pop(k)


def _cambiar(k: int, delta: int) -> None:
    carro = _carrito()
    if 0 <= k < len(carro) and not _fijo(carro[k]):
        carro[k]["cantidad"] = max(1, carro[k]["cantidad"] + delta)


def _vaciar() -> None:
    st.session_state[_CARRO] = []


def _procesar_codigo(productos, texto: str, desde_camara: bool = False) -> bool:
    """Agrega a la cuenta lo que dice un código escaneado. True si lo entendió (y el campo de búsqueda se limpia)."""
    r = escaneo.interpretar(productos, texto)
    item = escaneo.item_carrito(r)
    if item:
        _agregar(item["sku"], item["modo"], item["cantidad"], item.get("precio_fijo", 0))
        cuanto = f" · {kilo.formato_peso(r.gramos)}" if r.gramos else ""
        precio = f" · {cop(r.precio)}" if r.precio else ""
        st.session_state["aviso_escaner"] = f"Agregado: {r.nombre}{cuanto}{precio}"
        return True
    if r.tipo == escaneo.PRODUCTO:
        fila = productos[productos["sku"] == r.sku].iloc[0]
        if kilo.es_kg(fila["unidad_venta"]):
            st.session_state["pesar_sku"] = r.sku  # se pide el peso antes de agregarlo
        else:
            _agregar(r.sku, "unidad")
            st.session_state["aviso_escaner"] = f"Agregado: {r.nombre}"
        return True
    # Lo escrito que no es un código se sigue buscando por nombre; lo de la cámara o de balanza sí se avisa.
    if r.tipo == escaneo.INVALIDO or (r.tipo == escaneo.NO_EXISTE and (desde_camara or codigos.medida_variable(r.codigo))):
        st.session_state["aviso_error"] = r.mensaje + (" Créelo en Inventario → «Crear con código de barras»."
                                                       if r.tipo == escaneo.NO_EXISTE else "")
    return False


def _on_buscar(productos) -> None:
    q = st.session_state.get("buscar_producto", "").strip()
    if q and _procesar_codigo(productos, q):
        st.session_state["buscar_producto"] = ""


def _pesar(sku: str) -> None:
    st.session_state["pesar_sku"] = sku


def _pesaje(activos, disponibles: dict[str, int]) -> None:
    """Pide los gramos de un producto por kilo y lo agrega a la cuenta."""
    sku = st.session_state.get("pesar_sku")
    fila = activos[activos["sku"] == sku]
    if fila.empty:
        st.session_state.pop("pesar_sku", None)
        return
    p = fila.iloc[0]
    with st.container(border=True):
        st.markdown(f"**Peso de {p['nombre']}** · {cop(p['precio_venta'])} por kilo · "
                    f"hay {kilo.formato_peso(disponibles.get(sku, 0))}")
        gramos = st.number_input("Gramos (lo que marca la balanza; 1 kg = 1000 g)", min_value=1,
                                 max_value=kilo.MAX_GRAMOS, value=500, step=50, key=f"gramos_{sku}")
        st.markdown(f"{kilo.formato_peso(int(gramos))} = **{cop(kilo.total_por_peso(int(p['precio_venta']), int(gramos)))}**")
        c1, c2 = st.columns(2)
        if c1.button("Agregar a la cuenta", type="primary", width="stretch", key=f"pesar_ok_{sku}"):
            _agregar(sku, kilo.KG, int(gramos))
            st.session_state.pop("pesar_sku", None)
            st.rerun(scope="fragment")
        if c2.button("Cancelar", width="stretch", key=f"pesar_no_{sku}"):
            st.session_state.pop("pesar_sku", None)
            st.rerun(scope="fragment")


def _mas_vendidos(ctx: Ctx, activos):
    def calc():
        hoy = local_date(now_utc())
        _, i = analisis.filtrar(ctx.store.tabla(schema.VENTAS), ctx.store.tabla(schema.VENTA_ITEMS),
                                hoy - timedelta(days=30), hoy)
        top = analisis.top_productos(i, 500).sort_values("unidades", ascending=False).head(12)
        if top.empty:
            return activos.head(12)
        orden = {s: k for k, s in enumerate(top["sku"])}
        res = activos[activos["sku"].isin(top["sku"])]
        return res.assign(_o=res["sku"].map(orden)).sort_values("_o")

    return ctx.store.memo(f"mas_vendidos_{local_date(now_utc())}", calc)



def _tarjeta(p, disponible: int, clave: str) -> None:
    upp = int(p["unidades_paquete"])
    if kilo.es_kg(p["unidad_venta"]):
        with st.container(border=True, key=f"tarjeta_{clave}"):
            color = "red" if disponible <= 0 else ("orange" if disponible <= int(p["stock_minimo"]) else "gray")
            st.markdown("  \n".join([f"**{p['nombre']}**", f":gray[{p['presentacion']}]",
                                     f"Kilo **{cop(p['precio_venta'])}** · por kilo",
                                     f":{color}[hay {kilo.formato_peso(disponible)}]"]))
            st.button("Pesar", key=f"k_{clave}", on_click=_pesar, args=(p["sku"],), disabled=disponible <= 0,
                      width="stretch", type="primary", icon=":material/scale:")
        return
    with st.container(border=True, key=f"tarjeta_{clave}"):
        color = "red" if disponible <= 0 else ("orange" if disponible <= int(p["stock_minimo"]) else "gray")
        lineas = [f"**{p['nombre']}**", f":gray[{p['presentacion']}]", f"Und. **{cop(p['precio_venta'])}**"]
        if upp > 1:
            lineas.append(f"×{upp} **{cop(p['precio_paquete'])}**")
        lineas.append(f":{color}[hay {disponible}]")
        st.markdown("  \n".join(lineas))
        if upp > 1:
            b1, b2 = st.columns(2, gap="small")
            b1.button("+1", key=f"u_{clave}", on_click=_agregar, args=(p["sku"], "unidad"),
                      disabled=disponible <= 0, width="stretch", help="Agregar 1 unidad")
            b2.button(f"×{upp}", key=f"p_{clave}", on_click=_agregar, args=(p["sku"], "paquete"),
                      disabled=disponible < upp, width="stretch", type="primary",
                      help=f"Agregar el paquete completo de {upp}")
        else:
            st.button("Agregar", key=f"u_{clave}", on_click=_agregar, args=(p["sku"], "unidad"),
                      disabled=disponible <= 0, width="stretch", type="primary")


def _ultimo_recibo(ctx: Ctx) -> None:
    venta = st.session_state["ultima_venta"]
    items = ctx.store.tabla(schema.VENTA_ITEMS)
    texto = recibo_texto(venta, items[items["venta_id"] == venta["id"]], ctx.cfg)
    izq, der = st.columns([1, 1], gap="large")
    with izq:
        st.success(f"Venta V-{venta['id']} registrada por {cop(venta['total'])}.", icon=":material/check_circle:")
        if venta["medio_pago"] == "Efectivo" and venta["cambio"]:
            st.markdown(f"# Cambio: {cop(venta['cambio'])}")
        if st.button("Nueva venta", type="primary", width="stretch", icon=":material/add_shopping_cart:"):
            st.session_state.pop("ultima_venta", None)
            st.rerun(scope="fragment")
        tel = st.text_input("Celular del cliente (opcional, para enviar el recibo)", key="tel_recibo")
        st.link_button("Enviar recibo por WhatsApp", enlace_whatsapp(texto, tel), icon=":material/send:",
                       width="stretch")
    with der:
        st.code(texto, language=None, wrap_lines=True)


@st.fragment
def _pantalla(ctx: Ctx) -> None:
    mostrar()  # «Cambio guardado · Venta registrada» de la recarga anterior de esta parte
    _pantalla_contenido(ctx)
    mostrar()


def _pantalla_contenido(ctx: Ctx) -> None:
    if st.session_state.get("ultima_venta"):
        _ultimo_recibo(ctx)
        return
    activos = productos_activos(ctx)
    disponibles = stock(ctx)
    izq, der = st.columns([1.7, 1], gap="medium")
    with izq:
        _resumen_cuenta(activos)
        if st.toggle("Escanear con la cámara del celular", key="vender_camara"):
            leido = escaner("vender", ctx.paleta, texto_boton="📷 Escanear producto")
            if leido:
                _procesar_codigo(activos, leido, desde_camara=True)
        st.text_input(
            "Buscar o escanear",
            key="buscar_producto",
            placeholder="Escanee el código o escriba: águila lata, antioqueño media…",
            on_change=_on_buscar,
            args=(activos,),
            icon=":material/barcode_scanner:",
        )
        aviso = st.session_state.pop("aviso_escaner", None)
        if aviso:
            st.toast(aviso, icon=":material/check:")  # agregar a la cuenta no guarda nada todavía
        error = st.session_state.pop("aviso_error", None)
        if error:
            st.warning(error, icon=":material/barcode_reader:")
        if st.session_state.get("pesar_sku"):
            _pesaje(activos, disponibles)
        q = st.session_state.get("buscar_producto", "")
        if q:
            res = buscar(activos, q, limite=12)
            if res.empty:
                st.warning("No encontré ese producto. Revise el nombre o créelo en Inventario.")
        else:
            st.caption("Más vendidos · toque para agregar")
            res = _mas_vendidos(ctx, activos)
        # Rejilla que se acomoda sola al ancho de la pantalla (ver .st-key-tarjeta_ en views/ui.py).
        with st.container(horizontal=True, gap="small"):
            for k, (_, p) in enumerate(res.iterrows()):
                _tarjeta(p, disponibles.get(p["sku"], 0), f"{p['sku']}_{k}")
    with der:
        with st.container(border=True):
            _cuenta(ctx, activos)


def _resumen_cuenta(activos) -> None:
    """Una línea con lo que lleva la cuenta: en el celular la cuenta queda debajo de los productos."""
    carro = _carrito()
    if not carro:
        return
    try:
        total = sum(linea.total_linea for linea in cotizar(activos, [ItemCarrito(**it) for it in carro]))
    except VentaError:
        return
    renglones = len(carro)
    st.caption(f":material/shopping_cart: En la cuenta: {renglones} {'producto' if renglones == 1 else 'productos'} · "
               f"**{cop(total)}** · Cobrar en «Cuenta»")


def render(ctx: Ctx) -> None:
    encabezado("Vender", "Escanee o toque un producto · unidad o paquete")
    _pantalla(ctx)


def _cuenta(ctx: Ctx, activos) -> None:
    carro = _carrito()
    st.subheader("Cuenta", anchor=False)
    if not carro:
        st.info("Escanee un producto o toque **+1** (unidad) o **×6 / ×30** (paquete) en las tarjetas.", icon=":material/shopping_cart:")
        return
    try:
        lineas = cotizar(activos, [ItemCarrito(**it) for it in carro])
    except VentaError as exc:
        st.error(str(exc))
        st.session_state[_CARRO] = []
        return

    for k, linea in enumerate(lineas):
        fijo = _fijo(carro[k])
        if linea.modo == kilo.KG:
            balanza = " · precio de balanza" if carro[k].get("precio_fijo") else ""
            st.markdown(f"**{linea.nombre}**  \n{kilo.formato_peso(linea.cantidad)} × {cop(linea.precio_unitario)} "
                        f"por kilo{balanza}")
        else:
            unidad = f"paq. ×{linea.unidades // linea.cantidad}" if linea.modo == "paquete" else "und."
            balanza = " (precio de balanza)" if carro[k].get("precio_fijo") else ""
            st.markdown(f"**{linea.nombre}**  \n{linea.cantidad} {unidad} × {cop(linea.precio_unitario)}{balanza}")
        b1, b2, b3, tot = st.columns([1, 1, 1, 2.4], gap="small", vertical_alignment="center")
        tot.markdown(f"<div style='text-align:right;font-weight:700'>{cop(linea.total_linea)}</div>",
                     unsafe_allow_html=True)
        b1.button("", icon=":material/remove:", key=f"menos_{k}", on_click=_cambiar, args=(k, -1),
                  disabled=fijo or linea.cantidad <= 1, help="Una menos")
        b2.button("", icon=":material/add:", key=f"mas_{k}", on_click=_cambiar, args=(k, 1), disabled=fijo,
                  help="Una más")
        b3.button("", icon=":material/delete:", key=f"del_{k}", on_click=_quitar, args=(k,), help="Quitar")

    subtotal = sum(linea.total_linea for linea in lineas)
    sin_stock = faltantes(lineas, stock(ctx))
    for sku_falta, (nombre, pide, hay) in sin_stock.items():
        st.warning(
            f"Solo hay {cantidad_de(lineas, sku_falta, hay)} de «{nombre}» y la cuenta pide "
            f"{cantidad_de(lineas, sku_falta, pide)}. Baje la cantidad para poder cobrar.",
            icon=":material/inventory:",
        )
    st.divider()
    with st.expander("Descuento"):
        st.text_input("Descuento en pesos", value="0", key="descuento")
    try:
        descuento = parse_pesos(st.session_state.get("descuento", "0") or "0")
    except DineroInvalidoError:
        st.error("El descuento debe ser un valor en pesos sin decimales.")
        return
    total = max(subtotal - descuento, 0)
    if descuento:
        st.markdown(f"Subtotal {cop(subtotal)} · descuento −{cop(descuento)}")
    st.markdown(f"## Total {cop(total)}")

    medio = st.pills("Medio de pago", schema.MEDIOS_PAGO, default="Efectivo", key="medio_pago")
    recibido = 0
    if medio == "Efectivo":
        sugeridos = sorted({total, -(-total // 10000) * 10000, -(-total // 50000) * 50000})
        elegido = st.pills("Le entregaron", [cop(s) for s in sugeridos] + ["Otro valor"], key=f"rapido_{total}",
                           default=cop(sugeridos[0]))
        if elegido == "Otro valor":
            try:
                recibido = parse_pesos(st.text_input("Valor recibido", value=str(total), key=f"otro_{total}") or "0")
            except DineroInvalidoError:
                st.error("El valor recibido debe ser en pesos sin decimales.")
                return
        elif elegido:
            recibido = parse_pesos(elegido)
        else:
            recibido = total
        if recibido >= total:
            st.markdown(f"### Cambio: {cop(recibido - total)}")
        else:
            st.warning(f"Faltan {cop(total - recibido)}.")

    exigir = ctx.cfg.get("venta.verificar_edad", "si") == "si"
    edad = st.checkbox("Verifiqué que el cliente es **mayor de edad**", key="edad_ok") if exigir else True
    if st.button("Cobrar " + cop(total), type="primary", width="stretch", icon=":material/payments:",
                 disabled=medio is None or bool(sin_stock)):
        venta = ejecutar(
            lambda: registrar_venta(ctx.store, [ItemCarrito(**it) for it in carro], medio, descuento=descuento,
                                    recibido=recibido, edad_verificada=edad, exigir_edad=exigir),
            "Venta registrada",
        )
        if venta:
            st.session_state["ultima_venta"] = venta
            for clave in (_CARRO, "descuento", "edad_ok", "medio_pago", "buscar_producto"):
                st.session_state.pop(clave, None)
            st.rerun(scope="fragment")
    st.button("Vaciar cuenta", width="stretch", on_click=_vaciar)
    st.caption("Comprobante interno. La factura electrónica se emite con el facturador del negocio.")
