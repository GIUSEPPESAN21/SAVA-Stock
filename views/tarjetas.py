"""Tarjetas y listas en lugar de tablas.

El HTML se arma con funciones puras (fáciles de probar) y se pinta con un solo `st.markdown` por bloque,
así una lista de 12 tarjetas es un solo elemento en pantalla y no pesa en el celular.
Todo texto que viene de la base se escapa; el signo $ se escribe como entidad para que Streamlit no lo
confunda con una fórmula.

Es el mismo archivo en SAVA Basic y SAVA Stock: los colores salen de las variables `--sb-*` de cada negocio.
Regla de SAVA (dic-2026): las pantallas no usan tablas tipo Excel (`st.dataframe`); usan estas piezas.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from html import escape

import streamlit as st

from core.kilo import KG, es_kg, formato_peso

CSS = """<style>
.sj-rejilla { display: grid; grid-template-columns: repeat(auto-fill, minmax(255px, 1fr)); gap: .75rem; margin: .2rem 0 .4rem; }
.sj-tj { background: #FFFFFF; border: 1px solid var(--sb-linea); border-radius: 14px; padding: .8rem .95rem;
  box-shadow: 0 1px 3px rgba(15,23,42,.05); display: flex; flex-direction: column; gap: .45rem; min-width: 0; }
.sj-tj-cab { display: flex; justify-content: space-between; align-items: flex-start; gap: .6rem; }
.sj-tj-cab > div:first-child { min-width: 0; }
.sj-tj-tit { font-weight: 700; color: var(--sb-tinta); font-size: 1.02rem; line-height: 1.25; overflow-wrap: anywhere; }
.sj-tj-sub { color: var(--sb-gris); font-size: .88rem; margin-top: .1rem; }
.sj-tj-cifra { text-align: right; white-space: nowrap; }
.sj-tj-cifra b { display: block; font-size: 1.3rem; color: var(--sb-tinta); line-height: 1.1; }
.sj-tj-cifra span { font-size: .78rem; color: var(--sb-gris); }
.sj-tj-ets { display: flex; flex-wrap: wrap; gap: .3rem; }
.sj-tj-datos { display: grid; grid-template-columns: 1fr 1fr; gap: .35rem .8rem; margin: 0; }
.sj-tj-datos div { min-width: 0; }
.sj-tj-datos dt { font-size: .76rem; color: var(--sb-gris); font-weight: 600; }
.sj-tj-datos dd { margin: 0; font-size: .95rem; color: var(--sb-tinta); font-weight: 600; overflow-wrap: anywhere; }
.sj-tj-nota { font-size: .8rem; color: var(--sb-gris); border-top: 1px dashed var(--sb-linea); padding-top: .35rem;
  overflow-wrap: anywhere; margin-top: auto; }
.sj-tj-plana { border: 0; box-shadow: none; padding: 0; background: transparent; }
.sj-et { display: inline-block; border-radius: 999px; padding: .12rem .6rem; font-size: .78rem; font-weight: 700;
  white-space: nowrap; }
.sj-et-ok { background: #DCFCE7; color: #166534; }
.sj-et-aviso { background: #FEF3C7; color: #92400E; }
.sj-et-peligro { background: #FEE2E2; color: #B91C1C; }
.sj-et-info { background: var(--sb-claro); color: var(--sb-oscuro); }
.sj-et-neutro { background: #F1F5F9; color: #475569; }
.sj-lista { background: #FFFFFF; border: 1px solid var(--sb-linea); border-radius: 14px; overflow: hidden;
  margin: .2rem 0 .4rem; }
.sj-fl { display: flex; justify-content: space-between; align-items: center; gap: .8rem; padding: .6rem .9rem; }
.sj-fl + .sj-fl { border-top: 1px solid var(--sb-linea); }
.sj-fl-izq { min-width: 0; }
.sj-fl-der { text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: .15rem; flex-shrink: 0; }
.sj-fl-tit { font-weight: 600; color: var(--sb-tinta); overflow-wrap: anywhere; }
.sj-fl-det { font-size: .82rem; color: var(--sb-gris); }
.sj-fl-val { font-weight: 700; color: var(--sb-tinta); white-space: nowrap; }
.sj-fl-val, .sj-tj-cifra b { font-variant-numeric: tabular-nums; }
/* Tarjetas con botones o casillas (ventas, conteo): rejilla de cajas iguales. */
[data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_']) {
  display: grid !important; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); align-items: stretch !important; }
[data-testid='stHorizontalBlock'] > [data-testid='stLayoutWrapper']:has(> [class*='st-key-caja_']) {
  width: auto !important; min-width: 0 !important; max-width: none !important; height: 100%; }
[class*='st-key-caja_'] { background: #FFFFFF; border-radius: 14px !important; height: 100%; }
[class*='st-key-caja_'] > :last-child { margin-top: auto; }
@media (max-width: 640px) {
  .sj-rejilla { grid-template-columns: 1fr; gap: .55rem; }
  .sj-tj { padding: .7rem .8rem; }
  .sj-fl { padding: .55rem .75rem; }
  [data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_']) {
    grid-template-columns: minmax(0, 1fr); }
  [data-testid='stHorizontalBlock']:has(> [data-testid='stLayoutWrapper'] > [class*='st-key-caja_venta_']) {
    grid-template-columns: repeat(2, minmax(0, 1fr)); }
  [class*='st-key-caja_venta_'] .sj-tj-cab { flex-direction: column; gap: .15rem; }
  [class*='st-key-caja_venta_'] .sj-tj-cifra { text-align: left; }
}
</style>"""

# Tonos de las etiquetas de estado.
OK, AVISO, PELIGRO, INFO, NEUTRO = "ok", "aviso", "peligro", "info", "neutro"
TONOS = (OK, AVISO, PELIGRO, INFO, NEUTRO)

# Estados que ya usa el programa → color de su etiqueta.
TONO_ESTADO = {
    "OK": OK,
    "Bajo mínimo": AVISO,
    "Agotado": PELIGRO,
    "Se agota pronto": AVISO,
    "Vende a pérdida": PELIGRO,
    "Margen bajo": AVISO,
    "Sobrestock": INFO,
    "Sin ventas": NEUTRO,
    "activa": OK,
    "anulada": PELIGRO,
}


def tono(estado: str) -> str:
    return TONO_ESTADO.get(estado, NEUTRO)


def _t(texto: object) -> str:
    """Texto seguro para HTML dentro de st.markdown."""
    return escape("" if texto is None else str(texto)).replace("$", "&#36;").replace("\n", " ")


@dataclass
class Tarjeta:
    titulo: str
    subtitulo: str = ""
    etiquetas: list[tuple[str, str]] = field(default_factory=list)  # (texto, tono)
    datos: list[tuple[str, object]] = field(default_factory=list)  # (nombre, valor)
    cifra: tuple[str, object] | None = None  # dato principal, grande arriba a la derecha
    nota: str = ""


@dataclass
class Fila:
    titulo: str
    detalle: str = ""
    valor: object = ""
    valor_detalle: str = ""
    etiqueta: tuple[str, str] | None = None


def _etiqueta(texto: str, tono_: str) -> str:
    tono_ = tono_ if tono_ in TONOS else NEUTRO
    return f'<span class="sj-et sj-et-{tono_}">{_t(texto)}</span>'


def html_etiquetas(etiquetas: Sequence[tuple[str, str]]) -> str:
    """Varias etiquetas (texto, tono) seguidas, ya escapadas."""
    return "".join(_etiqueta(x, y) for x, y in etiquetas)


def html_tarjeta(t: Tarjeta, plana: bool = False) -> str:
    """`plana`: sin borde ni sombra, para ir dentro de un contenedor que ya los tiene."""
    cab = f'<div class="sj-tj-tit">{_t(t.titulo)}</div>'
    if t.subtitulo:
        cab += f'<div class="sj-tj-sub">{_t(t.subtitulo)}</div>'
    cifra = ""
    if t.cifra is not None:
        cifra = (f'<div class="sj-tj-cifra"><b>{_t(t.cifra[1])}</b>'
                 f'<span>{_t(t.cifra[0])}</span></div>')
    ets = html_etiquetas(t.etiquetas)
    ets = f'<div class="sj-tj-ets">{ets}</div>' if ets else ""
    datos = "".join(f"<div><dt>{_t(k)}</dt><dd>{_t(v)}</dd></div>" for k, v in t.datos)
    datos = f'<dl class="sj-tj-datos">{datos}</dl>' if datos else ""
    nota = f'<div class="sj-tj-nota">{_t(t.nota)}</div>' if t.nota else ""
    clase = "sj-tj sj-tj-plana" if plana else "sj-tj"
    return (f'<div class="{clase}"><div class="sj-tj-cab"><div>{cab}</div>{cifra}</div>'
            f"{ets}{datos}{nota}</div>")


def html_tarjetas(tarjetas: Sequence[Tarjeta]) -> str:
    return '<div class="sj-rejilla">' + "".join(html_tarjeta(t) for t in tarjetas) + "</div>"


def html_fila(f: Fila) -> str:
    izq = f'<div class="sj-fl-tit">{_t(f.titulo)}</div>'
    if f.detalle:
        izq += f'<div class="sj-fl-det">{_t(f.detalle)}</div>'
    der = f'<div class="sj-fl-val">{_t(f.valor)}</div>' if f.valor != "" else ""
    if f.valor_detalle:
        der += f'<div class="sj-fl-det">{_t(f.valor_detalle)}</div>'
    if f.etiqueta:
        der = _etiqueta(*f.etiqueta) + der
    return f'<div class="sj-fl"><div class="sj-fl-izq">{izq}</div><div class="sj-fl-der">{der}</div></div>'


def html_filas(filas: Sequence[Fila]) -> str:
    return '<div class="sj-lista">' + "".join(html_fila(f) for f in filas) + "</div>"


# ------------------------------------------------------------------ en pantalla
def visibles(clave: str, total: int, por_pagina: int) -> int:
    k = f"vermas_{clave}"
    return min(total, st.session_state.get(k, por_pagina))


def ver_mas(clave: str, mostrados: int, total: int, por_pagina: int) -> None:
    if mostrados >= total:
        return
    k = f"vermas_{clave}"
    faltan = total - mostrados
    if st.button(f"Ver {min(faltan, por_pagina)} más (quedan {faltan})", key=f"btn_{k}",
                 icon=":material/expand_more:", width="stretch"):
        st.session_state[k] = mostrados + por_pagina
        st.rerun()


def tarjetas(items: Sequence, armar: Callable[[object], Tarjeta], clave: str, por_pagina: int = 12) -> None:
    """Rejilla de tarjetas con «Ver más». `armar` convierte cada elemento en una Tarjeta (solo los visibles)."""
    total = len(items)
    if total == 0:
        return
    n = visibles(clave, total, por_pagina)
    st.markdown(html_tarjetas([armar(x) for x in items[:n]]), unsafe_allow_html=True)
    if total > por_pagina:
        st.caption(f"Mostrando {n} de {total}")
    ver_mas(clave, n, total, por_pagina)


def filas(items: Sequence, armar: Callable[[object], Fila], clave: str = "", por_pagina: int = 0) -> None:
    """Lista de renglones (nombre a la izquierda, valor a la derecha). Con `por_pagina` agrega «Ver más»."""
    total = len(items)
    if total == 0:
        return
    n = visibles(clave, total, por_pagina) if por_pagina else total
    st.markdown(html_filas([armar(x) for x in items[:n]]), unsafe_allow_html=True)
    if por_pagina:
        if total > por_pagina:
            st.caption(f"Mostrando {n} de {total}")
        ver_mas(clave, n, total, por_pagina)


def fecha_corta(iso: object) -> str:
    """«2026-12-13» → «13/12/2026». Si no es una fecha, devuelve el texto tal cual."""
    t = "" if iso is None else str(iso)
    partes = t[:10].split("-")
    if len(partes) == 3 and all(p.isdigit() for p in partes):
        return f"{partes[2]}/{partes[1]}/{partes[0]}" + t[10:]
    return t


def registros(df) -> list[dict]:
    """Filas de un DataFrame como diccionarios (para pasarlas a `tarjetas` o `filas`)."""
    return df.to_dict("records")


def decimal1(x: object) -> str:
    """Un decimal con coma: 2.25 → «2,3» (como se escribe en Colombia)."""
    try:
        return f"{float(x):.1f}".replace(".", ",")
    except (TypeError, ValueError):
        return str(x)


def unidades(n: object, singular: str = "und.", plural: str = "und.") -> str:
    n = int(n)
    return f"{n} {singular if n == 1 else plural}"


# --------------------------------------------- tarjetas que se repiten en varias pantallas
def tarjeta_pedido(r: dict, cop: Callable[[object], str]) -> Tarjeta:
    """Un producto del pedido sugerido (lo que falta, cuánto pedir y cuánto cuesta)."""
    stock, minimo = int(r["stock"]), int(r["stock_minimo"])
    ets = [("Agotado", PELIGRO)] if stock <= 0 else ([("Bajo mínimo", AVISO)] if stock <= minimo else [])
    paq = int(r.get("pedir_paquetes") or 0)
    if es_kg(r.get("unidad_venta", "")):
        return Tarjeta(
            titulo=r["nombre"], subtitulo=f"{r['categoria']} · {r['sku']} · por kilo",
            cifra=("pedir", formato_peso(r["pedir_unidades"])), etiquetas=ets,
            datos=[("Hay", formato_peso(stock)), ("Mínimo", formato_peso(minimo)),
                   ("Venta diaria", formato_peso(round(float(r["venta_diaria"])))), ("Costo aprox.", cop(r["costo_estimado"]))],
        )
    return Tarjeta(
        titulo=r["nombre"],
        subtitulo=f"{r['categoria']} · {r['sku']}",
        cifra=("pedir", f"{int(r['pedir_unidades'])} und."),
        etiquetas=ets,
        datos=[("Hay", stock), ("Mínimo", minimo), ("Venta diaria", decimal1(r["venta_diaria"])),
               ("Paquetes", paq if paq else "—"), ("Costo aprox.", cop(r["costo_estimado"]))],
    )


def tarjeta_venta(v: dict, cop: Callable[[object], str]) -> Tarjeta:
    """Encabezado de una venta: número, fecha, total, medio de pago y si se anuló."""
    ets = [(str(v["medio_pago"]), INFO)]
    if v["estado"] == "anulada":
        ets.append(("Anulada", PELIGRO))
    if int(v["descuento"]):
        ets.append((f"Descuento {cop(v['descuento'])}", AVISO))
    return Tarjeta(f"V-{int(v['id'])}", f"{fecha_corta(v['fecha_local'])} · {v['hora_local']}",
                   etiquetas=ets, cifra=("total", cop(v["total"])))


def fila_item(i: dict, cop: Callable[[object], str]) -> Fila:
    """Un renglón del recibo."""
    cant, und = int(i["cantidad"]), int(i["unidades"])
    if i["modo"] == KG:
        return Fila(i["nombre"], f"{formato_peso(cant)} · {cop(i['precio_unitario'])} por kilo", cop(i["total_linea"]))
    por = f"{cant} paq. · {und} und." if i["modo"] == "paquete" else f"{und} und."
    return Fila(i["nombre"], f"{por} · {cop(i['precio_unitario'])} c/u", cop(i["total_linea"]))


def tarjeta_cierre(c: dict, cop: Callable[[object], str]) -> Tarjeta:
    """Un cierre de caja anterior."""
    dif = int(c["diferencia"])
    et = ("Cuadró", OK) if dif == 0 else ((f"Sobran {cop(dif)}", INFO) if dif > 0 else (f"Faltan {cop(-dif)}", PELIGRO))
    return Tarjeta(
        fecha_corta(c["fecha_local"]), f"{int(c['num_ventas'])} ventas", etiquetas=[et],
        cifra=("contado", cop(c["efectivo_contado"])),
        datos=[("Base", cop(c["base_inicial"])), ("Ventas en efectivo", cop(c["ventas_efectivo"])),
               ("Esperado", cop(c["efectivo_esperado"])), ("Otros medios", cop(c["ventas_otros_medios"]))],
        nota=str(c.get("nota") or ""),
    )


def tarjeta_producto(r: dict, cop: Callable[[object], str], margen_bajo: int = 10) -> Tarjeta:
    """Un producto de Existencias: cuánto hay, precio, costo, margen y estado."""
    ets = [(r["estado"], tono(r["estado"]))]
    if int(r["precio_venta"]) and int(r["margen_pct"]) < margen_bajo:
        ets.append(("Margen bajo", AVISO))
    por_kilo = es_kg(r.get("unidad_venta", ""))
    if por_kilo:
        ets.append(("Por kilo", INFO))
    datos = [("Precio kilo" if por_kilo else "Precio und.", cop(r["precio_venta"]))]
    if int(r["precio_paquete"]):
        datos.append((f"Paquete x{int(r['unidades_paquete'])}", cop(r["precio_paquete"])))
    datos += [("Costo kilo" if por_kilo else "Costo", cop(r["costo"])), ("Margen", f"{int(r['margen_pct'])} %"),
              ("Mínimo", formato_peso(r["stock_minimo"]) if por_kilo else int(r["stock_minimo"])),
              ("Valor a costo", cop(r["valor_costo"]))]
    codigo = str(r.get("codigo_barras") or "").strip()
    return Tarjeta(
        titulo=r["nombre"], subtitulo=" · ".join(x for x in (str(r["presentacion"]), str(r["categoria"])) if x),
        cifra=("en stock", formato_peso(r["stock"]) if por_kilo else int(r["stock"])), etiquetas=ets, datos=datos,
        nota=f"Código {r['sku']}" + (f" · barras {codigo}" if codigo else ""),
    )


def fila_carga(f: dict, cop: Callable[[object], str]) -> Fila:
    """Un producto leído de la plantilla, antes de cargarlo."""
    det = " · ".join(x for x in (str(f.get("presentacion") or ""), str(f.get("categoria") or ""),
                                 f"costo {cop(f['costo'])}", f"stock inicial {int(f.get('stock_inicial') or 0)}") if x)
    return Fila(f["nombre"], det, cop(f["precio_venta"]))


def fila_vendido(r: dict, cop: Callable[[object], str], puesto: int = 0) -> Fila:
    """Un producto de «Más vendidos»."""
    utilidad = f"utilidad {cop(r['utilidad'])}" if "utilidad" in r else ""
    cuanto = formato_peso(r["unidades"]) if bool(r.get("por_kilo", False)) else unidades(r["unidades"])
    return Fila(f"{puesto}. {r['nombre']}" if puesto else r["nombre"], cuanto, cop(r["ventas"]), utilidad)


def fila_medio(r: dict, cop: Callable[[object], str]) -> Fila:
    """Ventas de un medio de pago."""
    n = int(r["num"])
    return Fila(str(r["medio_pago"]), f"{n} venta" if n == 1 else f"{n} ventas", cop(r["ventas"]))


def lista_ventas(ventas: Sequence[dict], cop: Callable[[object], str], al_ver: Callable[[dict], None],
                 por_pagina: int = 12) -> None:
    """Rejilla de ventas con botón «Ver» en cada una."""
    n = visibles("ventas", len(ventas), por_pagina)
    with st.container(horizontal=True, gap="small"):
        for v in ventas[:n]:
            with st.container(border=True, key=f"caja_venta_{int(v['id'])}"):
                st.markdown(html_tarjeta(tarjeta_venta(v, cop), plana=True), unsafe_allow_html=True)
                if st.button("Ver", key=f"ver_venta_{int(v['id'])}", icon=":material/receipt_long:", width="stretch"):
                    al_ver(v)
    if len(ventas) > por_pagina:
        st.caption(f"Mostrando {n} de {len(ventas)}")
    ver_mas("ventas", n, len(ventas), por_pagina)
