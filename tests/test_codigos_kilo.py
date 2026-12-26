"""Códigos de barras, Open Food Facts (sin red), lectura de fotos y venta por kilo.

Mismo archivo en SAVA Stock y SAVA Basic.
"""
from __future__ import annotations

import inspect
import io
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from core import analisis, codigos, escaneo, foto_codigo, kilo, openfoodfacts, reporte_pdf, schema
from core.inventario import (
    InventarioError,
    ProductoNuevo,
    ajustar_stock,
    crear_producto,
    editar_producto,
    pedido_sugerido,
    registrar_entrada,
    stock_por_sku,
    tabla_inventario,
)
from core.storage import MemoryBackend, Store, escribir_libro, leer_libro
from core.ventas import ItemCarrito, VentaError, anular_venta, cotizar, recibo_texto, registrar_venta

AHORA = datetime(2026, 12, 6, 2, 0, tzinfo=UTC)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "off"


def _vender(store: Store, items: list[ItemCarrito], **kw) -> dict:
    """registrar_venta en Stock pide la verificación de edad; en Basic no existe ese parámetro."""
    if "edad_verificada" in inspect.signature(registrar_venta).parameters:
        kw.setdefault("edad_verificada", True)
    return registrar_venta(store, items, "Efectivo", ahora=AHORA, **kw)


@pytest.fixture
def tienda() -> tuple[Store, dict[str, str]]:
    s = Store(MemoryBackend())
    s.cargar()
    skus = {
        "queso": crear_producto(s, ProductoNuevo("Queso campesino", "Alimentos", "", 18000, 12000, stock_minimo=500,
                                                 codigo_barras="123", stock_inicial=5000, unidad_venta="kg"), AHORA),
        "carne": crear_producto(s, ProductoNuevo("Carne molida", "Alimentos", "", 22000, 15500,
                                                 codigo_barras="2900456000006", stock_inicial=3000,
                                                 unidad_venta="kg"), AHORA),
        "gaseosa": crear_producto(s, ProductoNuevo("Gaseosa", "Bebidas", "400 ml", 2500, 1500,
                                                   codigo_barras="7702004003508", stock_inicial=20), AHORA),
        "pan": crear_producto(s, ProductoNuevo("Pan de la casa", "Alimentos", "Bolsa", 4000, 2000,
                                               codigo_barras="00789", stock_inicial=10), AHORA),
        "upc": crear_producto(s, ProductoNuevo("Importado", "Alimentos", "Lata", 9000, 6000,
                                               codigo_barras="012345678905", stock_inicial=4), AHORA),
    }
    return s, skus


# ------------------------------------------------------------------- códigos
def test_normalizar_y_digito_de_control():
    assert codigos.normalizar(" 7702 0040-03508\n") == "7702004003508"
    assert codigos.normalizar("ab c#12") == "abc12"
    assert codigos.normalizar(None) == ""
    assert codigos.digito_control("770200400350") == 8
    with pytest.raises(ValueError):
        codigos.digito_control("12a")
    for valido in ("7702004003508", "96385074", "012345678905", "10012345678902", "2000000000015"):
        assert codigos.es_gtin_valido(valido), valido
    for malo in ("7702004003509", "1234567", "abc", "123456789012345"):
        assert not codigos.es_gtin_valido(malo), malo
    assert codigos.formato("96385074") == "EAN-8"
    assert codigos.formato("012345678905") == "UPC-A"
    assert codigos.formato("10012345678902") == "GTIN-14"
    assert codigos.formato("12a") == ""
    assert codigos.gtin14("012345678905") == "00012345678905" == codigos.gtin14("0012345678905")
    assert codigos.gtin14("7702004003509") == ""


def test_codigos_de_balanza_gs1_colombia():
    peso = codigos.codigo_balanza("29", "123", 1250)
    assert peso[:12] == "290012301250" and codigos.es_gtin_valido(peso)
    v = codigos.medida_variable(peso)
    assert v == codigos.MedidaVariable("29", "00123", "peso", gramos=1250)
    assert codigos.medida_variable(codigos.codigo_balanza("24", "00001", 999)).gramos == 999
    for pref in ("25", "26", "27"):
        v = codigos.medida_variable(codigos.codigo_balanza(pref, "4567", 8900))
        assert v.tipo == "precio" and v.precio == 8900 and v.articulo == "04567"
    assert codigos.medida_variable("7702004003508") is None  # un producto normal
    assert codigos.medida_variable("2000000000015") is None  # 20: interno, no es de balanza
    assert codigos.medida_variable(peso[:-1] + "0") is None  # dígito de control malo
    assert codigos.codigo_articulo(peso) == "00123"
    assert codigos.codigo_articulo("123") == "00123"
    assert codigos.codigo_articulo("7702004003508") == ""
    for args in (("21", "1", 1), ("29", "1234567", 1), ("29", "1", 100000), ("29", "1", True)):
        with pytest.raises(ValueError):
            codigos.codigo_balanza(*args)


def test_leer_explica_lo_que_no_cuadra():
    assert codigos.leer("").mensaje
    malo = codigos.leer("7702004003509")
    assert malo.formato == "EAN-13" and not malo.valido and "control" in malo.mensaje
    bueno = codigos.leer("7702004003508")
    assert bueno.valido and bueno.variable is None and bueno.mensaje == ""
    assert codigos.leer("123").mensaje == "" and not codigos.leer("123").valido
    assert "tal cual" in codigos.leer("INT-ABC-1").mensaje
    assert codigos.leer(codigos.codigo_balanza("29", "1", 500)).variable.gramos == 500


# ----------------------------------------------------------------------- kilo
@pytest.mark.parametrize(
    ("precio", "gramos", "total"),
    [(18000, 1250, 22500), (18000, 1000, 18000), (1999, 500, 1000), (1999, 499, 998), (1, 500, 1), (1, 499, 0),
     (35000, 333, 11655), (22000, 1, 22), (3, 1500, 5)],
)
def test_total_por_peso_redondea_mitad_arriba_con_enteros(precio, gramos, total):
    assert kilo.total_por_peso(precio, gramos) == total


def test_kilo_utilidades():
    assert kilo.dividir_mitad_arriba(-1500, 1000) == -2
    assert kilo.dividir_mitad_arriba(-1499, 1000) == -1
    with pytest.raises(ValueError):
        kilo.dividir_mitad_arriba(1, 0)
    with pytest.raises(ValueError):
        kilo.total_por_peso(18000, 1.5)
    with pytest.raises(ValueError):
        kilo.total_por_peso(True, 100)
    assert kilo.gramos_por_precio(9000, 18000) == 500
    assert kilo.gramos_por_precio(1000, 3000) == 333
    with pytest.raises(ValueError):
        kilo.gramos_por_precio(9000, 0)
    assert kilo.formato_peso(750) == "750 g"
    assert kilo.formato_peso(1000) == "1 kg"
    assert kilo.formato_peso(1250) == "1,25 kg"
    assert kilo.formato_peso(12500) == "12,5 kg"
    assert kilo.formato_peso(1_234_005) == "1.234,005 kg"
    assert kilo.formato_peso(-1500) == "-1,5 kg"
    assert kilo.cantidad_texto(2500, "kg") == "2,5 kg" and kilo.cantidad_texto(7, "unidad") == "7"
    assert kilo.valor_a_costo(1500, 12000, "kg") == 18000 and kilo.valor_a_costo(3, 1000, "") == 3000
    assert kilo.es_kg(" KG ") and not kilo.es_kg("") and not kilo.es_kg(None)
    assert kilo.unidad_valida("") == "unidad" and kilo.unidad_valida("Kg") == "kg"
    with pytest.raises(ValueError):
        kilo.unidad_valida("litro")
    assert kilo.validar_gramos(1) == 1
    for malo in (0, kilo.MAX_GRAMOS + 1, 2.0):
        with pytest.raises(ValueError):
            kilo.validar_gramos(malo)


def test_base_vieja_sin_unidad_venta_sigue_cargando():
    viejo = pd.DataFrame([{"sku": "X-1", "nombre": "Arroz", "precio_venta": 2600, "costo": 2000, "activo": 1}])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        viejo.to_excel(xw, sheet_name=schema.PRODUCTOS, index=False)
    tablas = leer_libro(buf.getvalue())
    assert tablas[schema.PRODUCTOS].loc[0, "unidad_venta"] == ""
    assert not kilo.es_kg(tablas[schema.PRODUCTOS].loc[0, "unidad_venta"])
    assert "unidad_venta" in leer_libro(escribir_libro(tablas))[schema.PRODUCTOS].columns


# --------------------------------------------------------------- inventario kg
def test_producto_por_kilo_stock_en_gramos(tienda):
    s, k = tienda
    stock = stock_por_sku(s.tabla(schema.MOVIMIENTOS))
    assert stock[k["queso"]] == 5000  # 5 kg
    inv = tabla_inventario(s.tabla(schema.PRODUCTOS), s.tabla(schema.MOVIMIENTOS)).set_index("sku")
    assert inv.loc[k["queso"], "valor_costo"] == 60000  # 5 kg × 12.000
    assert inv.loc[k["gaseosa"], "valor_costo"] == 30000
    assert inv.loc[k["queso"], "unidad_venta"] == "kg" and inv.loc[k["pan"], "unidad_venta"] == "unidad"
    # entrada de 2,5 kg a 14.000/kg: promedio ponderado por gramos (5000 × 12.000 + 2500 × 14.000) / 7500
    registrar_entrada(s, k["queso"], 2500, 14000, ahora=AHORA)
    prod = s.tabla(schema.PRODUCTOS).set_index("sku")
    assert prod.loc[k["queso"], "costo"] == 12667
    assert ajustar_stock(s, k["queso"], 7000, "merma de corte", ahora=AHORA) == -500


def test_reglas_de_productos_por_kilo(tienda):
    s, k = tienda
    with pytest.raises(InventarioError, match="paquete"):
        crear_producto(s, ProductoNuevo("Fruta", "Alimentos", "", 5000, 3000, unidades_paquete=6, precio_paquete=1,
                                        unidad_venta="kg"), AHORA)
    with pytest.raises(InventarioError, match="unidad de venta"):
        crear_producto(s, ProductoNuevo("Leche", "Alimentos", "", 5000, 3000, unidad_venta="litro"), AHORA)
    with pytest.raises(InventarioError, match="gramos"):
        crear_producto(s, ProductoNuevo("Arena", "Otros", "", 5000, 3000, stock_inicial=2_000_000,
                                        unidad_venta="kg"), AHORA)
    with pytest.raises(InventarioError, match="stock debe estar en 0"):
        editar_producto(s, k["queso"], {"unidad_venta": "unidad"})
    with pytest.raises(InventarioError, match="unidad de venta"):
        editar_producto(s, k["queso"], {"unidad_venta": "litro"})
    with pytest.raises(InventarioError, match="paquete"):
        editar_producto(s, k["queso"], {"unidades_paquete": 6, "precio_paquete": 1000})
    nuevo = crear_producto(s, ProductoNuevo("Papa", "Alimentos", "", 3000, 2000, codigo_barras=" 7702-0040 "), AHORA)
    assert s.tabla(schema.PRODUCTOS).set_index("sku").loc[nuevo, "codigo_barras"] == "77020040"
    editar_producto(s, nuevo, {"unidad_venta": "kg", "codigo_barras": "45 6"})  # sin stock: sí se puede
    fila = s.tabla(schema.PRODUCTOS).set_index("sku").loc[nuevo]
    assert fila["unidad_venta"] == "kg" and fila["codigo_barras"] == "456"


def test_pedido_sugerido_de_producto_por_kilo(tienda):
    s, k = tienda
    ajustar_stock(s, k["queso"], 200, "conteo", ahora=AHORA)
    ped = pedido_sugerido(s.tabla(schema.PRODUCTOS), s.tabla(schema.MOVIMIENTOS), ahora=AHORA).set_index("sku")
    assert ped.loc[k["queso"], "pedir_unidades"] == 300  # gramos hasta el mínimo
    assert ped.loc[k["queso"], "costo_estimado"] == 3600  # 300 g × 12.000/kg
    assert ped.loc[k["queso"], "unidad_venta"] == "kg"


# --------------------------------------------------------------------- ventas kg
def test_venta_por_kilo_total_costo_stock_y_recibo(tienda):
    s, k = tienda
    items = [ItemCarrito(k["queso"], "kg", 1250), ItemCarrito(k["gaseosa"], "unidad", 2)]
    lineas = cotizar(s.tabla(schema.PRODUCTOS), items)
    assert lineas[0].total_linea == 22500 and lineas[0].costo_linea == 15000
    assert lineas[0].unidades == 1250 and lineas[0].precio_unitario == 18000
    venta = _vender(s, items)
    assert venta["total"] == 27500 and venta["costo_total"] == 18000
    stock = stock_por_sku(s.tabla(schema.MOVIMIENTOS))
    assert stock[k["queso"]] == 3750 and stock[k["gaseosa"]] == 18
    items_db = s.tabla(schema.VENTA_ITEMS)
    texto = recibo_texto(venta, items_db[items_db["venta_id"] == venta["id"]], {"negocio.nombre": "Demo"})
    assert "1,25 kg Queso campesino" in texto and "por kilo $ 18.000" in texto and "$ 22.500" in texto
    anular_venta(s, venta["id"], "cliente se arrepintió", ahora=AHORA)
    assert stock_por_sku(s.tabla(schema.MOVIMIENTOS))[k["queso"]] == 5000


def test_venta_por_kilo_valida(tienda):
    s, k = tienda
    p = s.tabla(schema.PRODUCTOS)
    with pytest.raises(VentaError, match="por kilo"):
        cotizar(p, [ItemCarrito(k["queso"], "unidad", 1)])
    with pytest.raises(VentaError, match="no se vende por kilo"):
        cotizar(p, [ItemCarrito(k["gaseosa"], "kg", 500)])
    with pytest.raises(VentaError, match="peso"):
        cotizar(p, [ItemCarrito(k["queso"], "kg", kilo.MAX_GRAMOS + 1)])
    with pytest.raises(VentaError, match="balanza"):
        cotizar(p, [ItemCarrito(k["gaseosa"], "unidad", 1, precio_fijo=-5)])
    with pytest.raises(VentaError, match="por unidad"):
        cotizar(p, [ItemCarrito(k["gaseosa"], "paquete", 1, precio_fijo=500)])
    with pytest.raises(VentaError, match="pide 6 kg, hay 5 kg"):
        _vender(s, [ItemCarrito(k["queso"], "kg", 6000)])


def test_precio_fijo_de_balanza(tienda):
    s, k = tienda
    p = s.tabla(schema.PRODUCTOS)
    kg, und = cotizar(p, [ItemCarrito(k["queso"], "kg", 500, precio_fijo=9100),
                          ItemCarrito(k["pan"], "unidad", 1, precio_fijo=3500)])
    assert (kg.total_linea, kg.unidades, kg.costo_linea) == (9100, 500, 6000)
    assert (und.total_linea, und.precio_unitario) == (3500, 3500)


def test_analisis_cuenta_cada_pesada_como_una_unidad(tienda):
    s, k = tienda
    _vender(s, [ItemCarrito(k["queso"], "kg", 1250), ItemCarrito(k["gaseosa"], "unidad", 2)])
    _vender(s, [ItemCarrito(k["queso"], "kg", 500)])
    v, i = s.tabla(schema.VENTAS), s.tabla(schema.VENTA_ITEMS)
    assert analisis.kpis(v, i).unidades == 4  # 2 pesadas + 2 gaseosas, no 1.752
    top = analisis.top_productos(i).set_index("sku")
    assert top.loc[k["queso"], "unidades"] == 1750 and bool(top.loc[k["queso"], "por_kilo"])
    assert not bool(top.loc[k["gaseosa"], "por_kilo"])
    cats = analisis.por_categoria(i, s.tabla(schema.PRODUCTOS)).set_index("categoria")
    assert cats.loc["Alimentos", "unidades"] == 2
    assert analisis.unidades_contables(i.head(0)).empty
    assert analisis.top_productos(i.head(0)).empty


def test_informe_pdf_muestra_kilos(tienda):
    s, k = tienda
    _vender(s, [ItemCarrito(k["queso"], "kg", 1250)])
    v, i = s.tabla(schema.VENTAS), s.tabla(schema.VENTA_ITEMS)
    ajustar_stock(s, k["queso"], 100, "conteo", ahora=AHORA)
    ped = pedido_sugerido(s.tabla(schema.PRODUCTOS), s.tabla(schema.MOVIMIENTOS), ahora=AHORA)
    top = analisis.top_productos(i)
    assert reporte_pdf._con_cantidad(top, "unidades", top["por_kilo"])["cant"].iloc[0] == "1,25 kg"
    assert reporte_pdf._con_cantidad(top.head(0), "unidades", None).empty
    hoy = AHORA.date()
    pdf = reporte_pdf.generar("Demo", hoy, hoy, analisis.kpis(v, i), top,
                              analisis.por_categoria(i, s.tabla(schema.PRODUCTOS)), analisis.por_medio(v), ped,
                              "Resumen", "06/12/2026 9:00 p. m.")
    assert pdf.startswith(b"%PDF")


# ------------------------------------------------------------------- escaneo
def test_escaneo_producto_normal_upc_y_ceros(tienda):
    s, k = tienda
    p = s.tabla(schema.PRODUCTOS)
    r = escaneo.interpretar(p, "7702004003508")
    assert (r.tipo, r.sku) == (escaneo.PRODUCTO, k["gaseosa"]) and escaneo.item_carrito(r) is None
    assert escaneo.interpretar(p, "0012345678905").sku == k["upc"]  # el UPC-A leído como EAN-13
    assert escaneo.interpretar(p, "7702004003509").tipo == escaneo.INVALIDO
    assert escaneo.interpretar(p, "").tipo == escaneo.INVALIDO
    assert escaneo.interpretar(p, codigos.con_control("770999999999")).tipo == escaneo.NO_EXISTE
    assert escaneo.interpretar(p, "0123").sku == k["queso"]  # número corto de balanza
    assert escaneo.interpretar(p, "55555").tipo == escaneo.NO_EXISTE
    assert escaneo.buscar_codigo(p.head(0), "7702004003508").empty
    assert escaneo.buscar_articulo(p, "").empty


def test_escaneo_codigo_de_peso_agrega_gramos(tienda):
    s, k = tienda
    p = s.tabla(schema.PRODUCTOS)
    r = escaneo.interpretar(p, codigos.codigo_balanza("29", "123", 1250))
    assert (r.tipo, r.sku, r.gramos) == (escaneo.PESO, k["queso"], 1250)
    assert escaneo.item_carrito(r) == {"sku": k["queso"], "modo": "kg", "cantidad": 1250}
    # el producto se registró con el código de balanza completo (valor 00000)
    r = escaneo.interpretar(p, codigos.codigo_balanza("24", "00456", 800))
    assert (r.sku, r.gramos) == (k["carne"], 800)
    linea = cotizar(p, [ItemCarrito(**escaneo.item_carrito(r))])[0]
    assert linea.total_linea == 17600  # 22.000 × 0,8 kg
    # peso en un producto por unidad, peso cero, artículo que no existe
    assert escaneo.interpretar(p, codigos.codigo_balanza("29", "789", 500)).tipo == escaneo.INVALIDO
    assert escaneo.interpretar(p, codigos.codigo_balanza("29", "123", 0)).tipo == escaneo.INVALIDO
    assert "ningún producto" in escaneo.interpretar(p, codigos.codigo_balanza("29", "999", 500)).mensaje


def test_escaneo_codigo_de_precio(tienda):
    s, k = tienda
    p = s.tabla(schema.PRODUCTOS)
    r = escaneo.interpretar(p, codigos.codigo_balanza("25", "123", 9000))
    assert (r.tipo, r.gramos, r.precio) == (escaneo.PRECIO, 500, 9000)  # 9.000 a 18.000/kg = 500 g
    assert escaneo.item_carrito(r) == {"sku": k["queso"], "modo": "kg", "cantidad": 500, "precio_fijo": 9000}
    r = escaneo.interpretar(p, codigos.codigo_balanza("27", "789", 3500))  # pan por unidad con precio
    assert escaneo.item_carrito(r) == {"sku": k["pan"], "modo": "unidad", "cantidad": 1, "precio_fijo": 3500}
    venta = _vender(s, [ItemCarrito(**escaneo.item_carrito(r))])
    assert venta["total"] == 3500
    assert escaneo.interpretar(p, codigos.codigo_balanza("26", "789", 0)).tipo == escaneo.INVALIDO
    assert escaneo.interpretar(p, codigos.codigo_balanza("26", "123", 1)).tipo == escaneo.INVALIDO  # < 1 g
    assert escaneo.item_carrito(escaneo.Resultado(escaneo.NO_EXISTE, "1")) is None


def test_escaneo_codigo_repetido_y_precio_kilo_cero(tienda):
    s, k = tienda
    crear_producto(s, ProductoNuevo("Otro", "Bebidas", "Botella", 2500, 1500, codigo_barras="0123"), AHORA)
    p = s.tabla(schema.PRODUCTOS)
    assert "varios" in escaneo.interpretar(p, codigos.codigo_balanza("29", "123", 100)).mensaje
    dup = p.copy()
    dup.loc[dup["sku"] == k["pan"], "codigo_barras"] = "7702004003508"
    assert "varios" in escaneo.interpretar(dup, "7702004003508").mensaje
    sin_precio = p.copy()
    sin_precio.loc[sin_precio["sku"] == k["carne"], "precio_venta"] = 0
    assert escaneo.interpretar(sin_precio, codigos.codigo_balanza("25", "456", 900)).tipo == escaneo.INVALIDO


# ------------------------------------------------------------ Open Food Facts
def _fixture(nombre: str) -> dict:
    return json.loads((FIXTURES / nombre).read_text(encoding="utf-8"))


class _Red:
    def __init__(self, respuestas):
        self.respuestas = list(respuestas)
        self.llamadas: list[tuple[str, dict, float]] = []

    def __call__(self, url, encabezados, timeout):
        self.llamadas.append((url, encabezados, timeout))
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_url_de_consulta():
    url = openfoodfacts.url_consulta("7702004003508")
    assert url == ("https://world.openfoodfacts.org/api/v2/product/7702004003508.json?fields=product_name,"
                   "product_name_es,brands,quantity,image_front_small_url,categories_tags")
    for malo in ("123", "abc", "123456789012345"):
        with pytest.raises(ValueError):
            openfoodfacts.url_consulta(malo)


def test_interpretar_respuestas_grabadas():
    p = openfoodfacts.interpretar("7702004003508", _fixture("encontrado_es.json"))
    assert p.nombre == "Gaseosa sabor manzana" and p.marca == "Marca Ficticia" and p.cantidad == "400 ml"
    assert p.imagen.startswith("https://images.openfoodfacts.org/")
    assert openfoodfacts.categoria_sugerida(p.categorias, ["Bebidas", "Gaseosa y agua"]) == "Gaseosa y agua"
    assert openfoodfacts.categoria_sugerida(p.categorias, ["Bebidas"]) == "Bebidas"
    assert openfoodfacts.categoria_sugerida(p.categorias, ["Ropa"]) == ""
    assert openfoodfacts.nombre_sugerido(p) == "Marca Ficticia Gaseosa sabor manzana"
    q = openfoodfacts.interpretar("3017620422003", _fixture("encontrado_sin_es.json"))
    assert q.nombre.startswith("'=HYPERLINK")  # limpiar(): nunca queda como fórmula
    assert "   " not in q.nombre
    assert q.imagen == ""  # http (no https): no se muestra
    assert openfoodfacts.categoria_sugerida(q.categorias, ["Alimentos", "General"]) == "Alimentos"
    assert openfoodfacts.nombre_sugerido(openfoodfacts.ProductoOFF("1", "Postobón Manzana", "Postobón", "", "", ())) \
        == "Postobón Manzana"
    assert openfoodfacts.interpretar("7709999999991", _fixture("no_encontrado.json")) is None
    assert openfoodfacts.interpretar("7702004003508", _fixture("sin_nombre.json")) is None
    assert openfoodfacts.interpretar("1", None) is None
    assert openfoodfacts.interpretar("1", {"status": 1, "product": "x"}) is None


def test_interpretar_descarta_datos_raros():
    datos = {"status": 1, "product": {"product_name": ["lista"], "product_name_es": {"a": 1}}}
    assert openfoodfacts.interpretar("1", datos) is None
    datos = {"status": "1", "product": {"product_name": "Agua", "categories_tags": "en:waters",
                                         "image_front_small_url": "https://evil.example.com/openfoodfacts.org.jpg"}}
    p = openfoodfacts.interpretar("1", datos)
    assert p.nombre == "Agua" and p.categorias == () and p.imagen == ""
    assert openfoodfacts.imagen_segura("https://static.openfoodfacts.net/x.jpg")
    assert openfoodfacts.imagen_segura(123) == ""
    assert openfoodfacts.imagen_segura("https://openfoodfacts.org.evil.com/x.jpg") == ""


def test_cliente_memoria_limite_y_errores():
    red = _Red([(200, _fixture("encontrado_es.json")), (404, _fixture("no_encontrado.json")),
                OSError("sin red"), (503, None), (200, None)])
    c = openfoodfacts.Cliente(red, user_agent="SAVA-Prueba/1.0 (soporte SAVA Software)")
    a = c.consultar("7702004003508")
    assert a.estado == openfoodfacts.ENCONTRADO and a.producto.nombre == "Gaseosa sabor manzana"
    assert c.consultar(" 7702004003508 ") is a  # de memoria: no vuelve a llamar
    assert len(red.llamadas) == 1
    url, encabezados, timeout = red.llamadas[0]
    assert "7702004003508" in url and timeout == openfoodfacts.TIMEOUT_S == 5.0
    assert encabezados["User-Agent"] == "SAVA-Prueba/1.0 (soporte SAVA Software)" and "@" not in encabezados["User-Agent"]
    assert c.consultar("7709999999991").estado == openfoodfacts.NO_ENCONTRADO
    assert c.consultar("7709999999991").estado == openfoodfacts.NO_ENCONTRADO and len(red.llamadas) == 2
    assert c.consultar("96385074").estado == openfoodfacts.ERROR  # sin red: no se guarda
    assert c.consultar("96385074").estado == openfoodfacts.ERROR  # 503
    assert c.consultar("96385074").estado == openfoodfacts.NO_ENCONTRADO  # 200 sin JSON
    assert c.consultar("123").estado == openfoodfacts.INVALIDO
    assert openfoodfacts.USER_AGENT == "SAVA-Stock/1.0 (soporte SAVA Software)"


def test_limitador_15_por_minuto_y_memoria_acotada():
    t = [0.0]
    lim = openfoodfacts.Limitador(reloj=lambda: t[0])
    assert all(lim.permitir() for _ in range(15))
    assert not lim.permitir()
    t[0] = 60.0
    assert lim.permitir()
    red = _Red([(200, _fixture("encontrado_es.json"))] * 3)
    c = openfoodfacts.Cliente(red, limitador=openfoodfacts.Limitador(limite=2, reloj=lambda: 0.0), max_memoria=1)
    assert c.consultar("7702004003508").estado == openfoodfacts.ENCONTRADO
    assert c.consultar("96385074").estado == openfoodfacts.ENCONTRADO
    assert c.consultar("7702004003508").estado == openfoodfacts.LIMITE  # salió de la memoria y ya no hay cupo


def test_adaptador_requests_sin_red():
    import requests

    class _Resp:
        def __init__(self, status, contenido, datos):
            self.status_code, self.content, self._datos = status, contenido, datos

        def json(self):
            if isinstance(self._datos, Exception):
                raise self._datos
            return self._datos

    class _Sesion:
        def __init__(self, respuestas):
            self.respuestas, self.kw = list(respuestas), []

        def get(self, url, **kw):
            self.kw.append(kw)
            r = self.respuestas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    sesion = _Sesion([_Resp(200, b"{}", {"status": 0}), _Resp(200, b"x", ValueError("no es JSON")),
                      _Resp(200, b"", None), requests.ConnectionError("caído")])
    obtener = openfoodfacts.obtener_con_requests(sesion)
    assert obtener("https://x", {"User-Agent": "a"}, 5.0) == (200, {"status": 0})
    assert sesion.kw[0] == {"headers": {"User-Agent": "a"}, "timeout": 5.0, "allow_redirects": False}
    assert obtener("https://x", {}, 5.0) == (200, None)
    assert obtener("https://x", {}, 5.0) == (200, None)
    with pytest.raises(OSError):
        obtener("https://x", {}, 5.0)


# ------------------------------------------------------------- foto del código
def _png_codigo(texto: str, formato) -> bytes:
    import numpy as np
    import zxingcpp
    from PIL import Image

    img = Image.fromarray(np.asarray(zxingcpp.create_barcode(texto, formato).to_image(scale=4)))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=90)
    return buf.getvalue()


def test_leer_codigo_de_una_foto():
    import zxingcpp

    assert foto_codigo.disponible()
    assert foto_codigo.leer_foto(_png_codigo("7702004003508", zxingcpp.BarcodeFormat.EAN13)) == ["7702004003508"]
    assert foto_codigo.leer_foto(_png_codigo("96385074", zxingcpp.BarcodeFormat.EAN8)) == ["96385074"]
    assert foto_codigo.leer_foto(b"no es una imagen") == []
    assert foto_codigo.leer_foto(b"") == []
    assert foto_codigo.leer_foto(b"0" * (foto_codigo.MAX_BYTES + 1)) == []
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (60, 40)).save(buf, "PNG")
    assert foto_codigo.leer_foto(buf.getvalue()) == []


def test_componente_escaner_sin_cdn_y_con_licencia():
    carpeta = Path(__file__).resolve().parent.parent / "views" / "escaner_web"
    html = (carpeta / "index.html").read_text(encoding="utf-8")
    js = (carpeta / "escaner.js").read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html.replace("https)", "")  # nada se carga de internet
    assert "zxing-library-0.23.0.min.js" in html and "facingMode" in js and "environment" in js
    assert "streamlit:componentReady" in js and "streamlit:setComponentValue" in js
    assert "#" not in html.split("<style>")[1].split("</style>")[0]  # colores solo con variables --sb-*
    lib = (carpeta / "zxing-library-0.23.0.min.js").read_text(encoding="utf-8")
    assert lib.startswith("/*! @zxing/library 0.23.0 | Apache License 2.0")
    assert "Apache License" in (carpeta / "LICENSE-zxing-library.txt").read_text(encoding="utf-8")


def test_carga_masiva_con_y_sin_columna_unidad_venta():
    from core import catalogo

    base = {"categoria": "Alimentos", "presentacion": "", "unidades_paquete": 1, "precio_venta": 18000,
            "precio_paquete": 0, "costo": 12000, "stock_minimo": 500, "stock_inicial": 3000, "codigo_barras": ""}
    viejo = pd.DataFrame([{**base, "nombre": "Queso"}])
    filas, errores = catalogo.validar_carga(viejo)
    assert not errores and filas[0]["unidad_venta"] == "unidad"
    nuevo = pd.DataFrame([{**base, "nombre": "Queso", "unidad_venta": "kg"},
                          {**base, "nombre": "Malo", "unidad_venta": "litro"},
                          {**base, "nombre": "Paca", "unidad_venta": "kg", "unidades_paquete": 6, "precio_paquete": 9}])
    filas, errores = catalogo.validar_carga(nuevo)
    assert [f["unidad_venta"] for f in filas] == ["kg"] and len(errores) == 2
    assert catalogo.COLUMNA_UNIDAD in catalogo.plantilla_carga().columns
