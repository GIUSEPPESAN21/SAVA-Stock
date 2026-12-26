"""Sugerencia de nombre y categoría por código de barras desde Open Food Facts.

Módulo puro: la red se inyecta (`Obtener`). El adaptador con `requests` vive al final y la pantalla lo usa.

- Solo se envía el código de barras (nada del negocio ni de quien vende).
- Límite documentado por Open Food Facts: 15 consultas de producto por minuto por IP. `Cliente` guarda
  cada respuesta por código (encontrado o no) y nunca pasa de ese límite.
- Licencias: la base de datos es ODbL y las imágenes CC BY-SA. Donde se muestre la sugerencia va el
  crédito `CREDITO`. La imagen no se descarga ni se guarda: solo se muestra desde su dirección https.
- Si la consulta falla o no encuentra nada, el producto se crea igual (la sugerencia es opcional).
"""
from __future__ import annotations

import time
from collections import OrderedDict, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import urlparse

from core.codigos import normalizar
from core.textos import limpiar

URL = "https://world.openfoodfacts.org/api/v2/product/{code}.json"
CAMPOS = "product_name,product_name_es,brands,quantity,image_front_small_url,categories_tags"
USER_AGENT = "SAVA-Stock/1.0 (soporte SAVA Software)"
TIMEOUT_S = 5.0
LIMITE_POR_MINUTO = 15
CREDITO = "Datos: Open Food Facts (ODbL)"
FUENTE = "https://world.openfoodfacts.org"
_HOSTS_IMAGEN = ("openfoodfacts.org", "openfoodfacts.net")

# (etiqueta de Open Food Facts, categoría de SAVA): la primera que exista en las categorías del negocio gana.
MAPA_CATEGORIAS: tuple[tuple[str, str], ...] = (
    ("en:aguardientes", "Aguardiente"),
    ("en:rums", "Ron"),
    ("en:whiskies", "Whisky"),
    ("en:vodkas", "Vodka"),
    ("en:tequilas", "Tequila"),
    ("en:wines", "Vino"),
    ("en:beers", "Cerveza"),
    ("en:energy-drinks", "Energizante"),
    ("en:waters", "Gaseosa y agua"),
    ("en:sodas", "Gaseosa y agua"),
    ("en:carbonated-drinks", "Gaseosa y agua"),
    ("en:chips-and-fries", "Pasabocas"),
    ("en:crisps", "Pasabocas"),
    ("en:salty-snacks", "Pasabocas"),
    ("en:snacks", "Pasabocas"),
    ("en:alcoholic-beverages", "Bebidas"),
    ("en:beverages", "Bebidas"),
    ("en:cleaning-products", "Aseo y hogar"),
    ("en:hygiene", "Cuidado personal"),
    ("en:foods", "Alimentos"),
    ("en:plant-based-foods-and-beverages", "Alimentos"),
    ("en:dairies", "Alimentos"),
    ("en:groceries", "Alimentos"),
    ("en:snacks", "Alimentos"),
    ("en:sweet-snacks", "Alimentos"),
    ("en:breakfasts", "Alimentos"),
    ("en:meals", "Alimentos"),
)

ENCONTRADO = "encontrado"
NO_ENCONTRADO = "no_encontrado"
ERROR = "error"
LIMITE = "limite"
INVALIDO = "invalido"


@dataclass(frozen=True)
class ProductoOFF:
    codigo: str
    nombre: str
    marca: str
    cantidad: str  # «750 ml», «500 g» (texto de Open Food Facts)
    imagen: str  # dirección https de la foto pequeña, o ""
    categorias: tuple[str, ...]  # etiquetas «en:…»


@dataclass(frozen=True)
class Consulta:
    estado: str  # ENCONTRADO | NO_ENCONTRADO | ERROR | LIMITE | INVALIDO
    producto: ProductoOFF | None = None
    mensaje: str = ""


# Obtener(url, encabezados, timeout_s) -> (código HTTP, JSON ya leído o None). Levanta OSError si no hay red.
Obtener = Callable[[str, dict[str, str], float], tuple[int, object]]


def url_consulta(codigo: str) -> str:
    """Dirección de consulta para un código EAN/UPC (8 a 14 dígitos)."""
    codigo = normalizar(codigo)
    if not (codigo.isdigit() and 8 <= len(codigo) <= 14):
        raise ValueError("Open Food Facts solo se consulta con códigos EAN/UPC de 8 a 14 dígitos.")
    return URL.format(code=codigo) + "?fields=" + CAMPOS


def _texto(valor: object, largo: int) -> str:
    if valor is None or isinstance(valor, (dict, list, tuple)):
        return ""
    return limpiar(valor, largo)


def imagen_segura(url: object) -> str:
    """La dirección de la foto solo si es https y de Open Food Facts; si no, ""."""
    if not isinstance(url, str) or len(url) > 500:
        return ""
    p = urlparse(url.strip())
    host = (p.hostname or "").lower()
    if p.scheme != "https" or not any(host == h or host.endswith("." + h) for h in _HOSTS_IMAGEN):
        return ""
    return url.strip()


def interpretar(codigo: str, datos: object) -> ProductoOFF | None:
    """Convierte la respuesta JSON de la API v2 en `ProductoOFF`; None si no trae el producto o un nombre."""
    if not isinstance(datos, dict) or datos.get("status") not in (1, "1"):
        return None
    p = datos.get("product")
    if not isinstance(p, dict):
        return None
    nombre = _texto(p.get("product_name_es"), 120) or _texto(p.get("product_name"), 120)
    if not nombre:
        return None
    marcas = _texto(p.get("brands"), 80)
    tags = p.get("categories_tags")
    categorias = tuple(
        t.strip().lower()[:80] for t in tags if isinstance(t, str) and t.strip()
    )[:40] if isinstance(tags, list) else ()
    return ProductoOFF(
        codigo=normalizar(codigo),
        nombre=nombre,
        marca=marcas.split(",")[0].strip(),
        cantidad=_texto(p.get("quantity"), 40),
        imagen=imagen_segura(p.get("image_front_small_url")),
        categorias=categorias,
    )


def categoria_sugerida(categorias: Sequence[str], opciones: Sequence[str]) -> str:
    """La categoría del negocio que mejor corresponde a las etiquetas de Open Food Facts ("" si ninguna)."""
    disponibles = set(opciones)
    tags = set(categorias)
    for tag, cat in MAPA_CATEGORIAS:
        if tag in tags and cat in disponibles:
            return cat
    return ""


def nombre_sugerido(p: ProductoOFF) -> str:
    """Nombre con la marca delante si el nombre no la trae: «Postobón Manzana»."""
    if p.marca and p.marca.lower() not in p.nombre.lower():
        return limpiar(f"{p.marca} {p.nombre}", 120)
    return p.nombre


class Limitador:
    """Ventana deslizante: como mucho `limite` consultas en `ventana_s` segundos."""

    def __init__(self, limite: int = LIMITE_POR_MINUTO, ventana_s: float = 60.0,
                 reloj: Callable[[], float] = time.monotonic) -> None:
        self.limite, self.ventana_s, self.reloj = limite, ventana_s, reloj
        self._marcas: deque[float] = deque()

    def permitir(self) -> bool:
        ahora = self.reloj()
        while self._marcas and ahora - self._marcas[0] >= self.ventana_s:
            self._marcas.popleft()
        if len(self._marcas) >= self.limite:
            return False
        self._marcas.append(ahora)
        return True


class Cliente:
    """Consultas a Open Food Facts con memoria por código y límite por minuto.

    Una sola instancia por servidor (la pantalla la guarda con `st.cache_resource`): así todas las sesiones
    comparten la memoria y el límite, que Open Food Facts cuenta por IP.
    """

    def __init__(self, obtener: Obtener, user_agent: str = USER_AGENT, limitador: Limitador | None = None,
                 max_memoria: int = 512) -> None:
        self.obtener = obtener
        self.user_agent = user_agent
        self.limitador = limitador or Limitador()
        self.max_memoria = max_memoria
        self._memoria: OrderedDict[str, Consulta] = OrderedDict()

    def consultar(self, codigo: str) -> Consulta:
        codigo = normalizar(codigo)
        try:
            url = url_consulta(codigo)
        except ValueError as exc:
            return Consulta(INVALIDO, mensaje=str(exc))
        guardada = self._memoria.get(codigo)
        if guardada is not None:
            self._memoria.move_to_end(codigo)
            return guardada
        if not self.limitador.permitir():
            return Consulta(LIMITE, mensaje="Muchas consultas seguidas: espere un minuto o escriba el nombre.")
        try:
            estado_http, datos = self.obtener(url, {"User-Agent": self.user_agent, "Accept": "application/json"},
                                              TIMEOUT_S)
        except (OSError, ValueError):
            return Consulta(ERROR, mensaje="No pude consultar Open Food Facts. Escriba el nombre a mano.")
        if estado_http == 200 or estado_http == 404:
            producto = interpretar(codigo, datos)
            res = Consulta(ENCONTRADO, producto) if producto else Consulta(
                NO_ENCONTRADO, mensaje="Open Food Facts no tiene este código. Escriba el nombre.")
            self._guardar(codigo, res)
            return res
        return Consulta(ERROR, mensaje=f"Open Food Facts respondió {int(estado_http)}. Escriba el nombre a mano.")

    def _guardar(self, codigo: str, res: Consulta) -> None:
        self._memoria[codigo] = res
        self._memoria.move_to_end(codigo)
        while len(self._memoria) > self.max_memoria:
            self._memoria.popitem(last=False)


def obtener_con_requests(sesion=None) -> Obtener:
    """Adaptador de red con `requests` (timeout obligatorio, sin redirecciones a otros sitios)."""

    def obtener(url: str, encabezados: dict[str, str], timeout_s: float) -> tuple[int, object]:
        import requests  # se importa aquí: el resto del módulo no depende de la red

        http = sesion or requests
        try:
            r = http.get(url, headers=encabezados, timeout=timeout_s, allow_redirects=False)
        except requests.RequestException as exc:
            raise OSError(str(exc)) from exc
        try:
            datos = r.json() if r.content and len(r.content) <= 200_000 else None
        except ValueError:
            datos = None
        return int(r.status_code), datos

    return obtener
