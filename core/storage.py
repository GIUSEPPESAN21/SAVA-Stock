"""Capa de datos: libro de Excel en un repositorio privado de GitHub.

- `GitHubBackend` lee y escribe `SAVA_STOCK_DB.xlsx` con la API de contenidos
  de GitHub. El token vive solo en `st.secrets` (nunca en el código).
- Cada escritura va con el `sha` de la versión que se leyó. Si alguien
  guardó otra versión en el medio, GitHub responde 409/422 y la app NO
  sobrescribe: recarga y pide repetir la operación (`ConflictoError`).
- `Store.transaction()` es atómica: trabaja sobre copias de las tablas y
  solo reemplaza los datos en memoria cuando la nube confirmó el guardado.
  Si algo falla a mitad de camino, no queda nada a medias.
- `LocalBackend` (archivo en disco) y `MemoryBackend` sirven para pruebas,
  desarrollo y el modo demo sin conexión.
"""
from __future__ import annotations

import atexit
import base64
import hashlib
import io
import random
import threading
import time
import weakref
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import pandas as pd
import requests

from core import schema
from core.timeutil import now_utc, to_iso_utc

GITHUB_API = "https://api.github.com"
_TIMEOUT = 25
_REINTENTOS_GUARDADO = 6  # choques con otro negocio que guarda a la vez en el mismo repositorio


class ConflictoError(Exception):
    """Otra sesión guardó cambios primero; hay que repetir la operación."""


class BaseNoDisponibleError(Exception):
    """No se pudo leer ni escribir la base de datos."""


class Backend(Protocol):
    def load(self) -> tuple[bytes | None, str | None]: ...

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str: ...

    def descripcion(self) -> str: ...


# ----------------------------------------------------------------- backends
class MemoryBackend:
    def __init__(self) -> None:
        self.data: bytes | None = None
        self.sha: str | None = None
        self.guardados = 0

    def load(self) -> tuple[bytes | None, str | None]:
        return self.data, self.sha

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        if sha != self.sha:
            raise ConflictoError("La base cambió desde la última lectura.")
        self.data = data
        self.sha = hashlib.sha1(data).hexdigest()
        self.guardados += 1
        return self.sha

    def descripcion(self) -> str:
        return "Memoria (modo demo sin conexión)"


class LocalBackend:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> tuple[bytes | None, str | None]:
        if not self.path.exists():
            return None, None
        data = self.path.read_bytes()
        return data, hashlib.sha1(data).hexdigest()

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        actual, actual_sha = self.load()
        if actual_sha != sha:
            raise ConflictoError("La base cambió desde la última lectura.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(self.path)
        return hashlib.sha1(data).hexdigest()

    def descripcion(self) -> str:
        return f"Archivo local ({self.path.name})"


def error_http(respuesta, accion: str) -> BaseNoDisponibleError:
    """Mensaje claro según la respuesta de GitHub (nunca incluye el token)."""
    codigo = respuesta.status_code
    cabeceras = getattr(respuesta, "headers", None) or {}
    if codigo == 429 or (codigo == 403 and (cabeceras.get("retry-after")
                                            or cabeceras.get("x-ratelimit-remaining") == "0")):
        return BaseNoDisponibleError(f"GitHub pidió esperar un momento (límite de uso) al {accion}.")
    if codigo in (401, 403):
        return BaseNoDisponibleError(
            "GitHub rechazó el token (401/403). Revisa GITHUB_TOKEN y sus permisos en los secrets."
        )
    return BaseNoDisponibleError(f"GitHub respondió {codigo} al {accion}.")


def comprobar_repo(http, repo: str, cabeceras: dict[str, str]) -> None:
    """Un 404 puede ser «el archivo no existe» o «el token ya no ve el repositorio». Si es lo segundo, se avisa:
    abrir una base vacía haría creer que se perdieron los datos."""
    try:
        r = http.get(f"{GITHUB_API}/repos/{repo}", headers={**cabeceras, "Accept": "application/vnd.github+json"},
                     timeout=_TIMEOUT)
    except requests.RequestException as exc:
        raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
    if r.status_code == 404:
        raise BaseNoDisponibleError(
            f"El token no ve el repositorio de datos ({repo}). Revisa GITHUB_REPO y si el token venció."
        )
    if r.status_code != 200:
        raise error_http(r, "comprobar el repositorio de datos")


def pausa_reintento(intento: int) -> None:
    """Espera corta y al azar: dos negocios que chocaron no vuelven a chocar al mismo tiempo."""
    time.sleep(min(0.25 * 2**intento, 4.0) * random.uniform(0.5, 1.0))


_REINTENTOS_LECTURA = 3  # una lectura que falla por la red o por GitHub caído se intenta otra vez antes de avisar


def leer_con_reintentos(http, url: str, **kwargs):
    """GET a GitHub con reintentos cortos: un corte de red de un segundo no tumba la pantalla.

    Solo se repiten las fallas pasajeras (sin conexión, 5xx o «espere un momento» 429). Un 401/403/404 vuelve
    de una vez, porque repetirlo no lo arregla. Leer no cambia nada en la nube, así que repetir es seguro.
    """
    for intento in range(_REINTENTOS_LECTURA):
        ultimo = intento == _REINTENTOS_LECTURA - 1
        try:
            r = http.get(url, timeout=_TIMEOUT, **kwargs)
        except requests.RequestException as exc:
            if ultimo:
                raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
            pausa_reintento(intento)
            continue
        if (r.status_code >= 500 or r.status_code == 429) and not ultimo:
            pausa_reintento(intento)
            continue
        return r
    raise AssertionError("inalcanzable")  # pragma: no cover


def sha_git(data: bytes) -> str:
    """El `sha` que GitHub le da a un archivo con este contenido."""
    return hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()


class GitHubBackend:
    """Libro de Excel en un repositorio privado, vía la API de contenidos.

    Varios negocios comparten el repositorio. GitHub rechaza (409) dos guardados simultáneos en la misma rama
    aunque sean de archivos distintos: ese choque se reintenta solo. Únicamente si ESTE archivo cambió en la
    nube es un conflicto de verdad (`ConflictoError`).
    """

    def __init__(
        self,
        repo: str,
        token: str,
        path: str = "SAVA_STOCK_DB.xlsx",
        branch: str = "main",
        session: requests.Session | None = None,
    ) -> None:
        if not repo or "/" not in repo:
            raise ValueError("GITHUB_REPO debe tener la forma 'usuario/repositorio'.")
        if not token:
            raise ValueError("Falta GITHUB_TOKEN en los secrets.")
        self.repo = repo
        self.path = path
        self.branch = branch
        self._http = session or requests.Session()
        self._sin_respuesta: set[str] = set()  # envíos cuya respuesta se perdió: pudieron quedar guardados
        self._headers = {
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    def _url(self) -> str:
        return f"{GITHUB_API}/repos/{self.repo}/contents/{self.path}"

    def load(self) -> tuple[bytes | None, str | None]:
        r = leer_con_reintentos(self._http, self._url(), params={"ref": self.branch},
                                headers={**self._headers, "Accept": "application/vnd.github.object+json"})
        if r.status_code == 404:
            comprobar_repo(self._http, self.repo, self._headers)
            return None, None
        if r.status_code != 200:
            raise error_http(r, "leer la base")
        meta = r.json()
        sha = meta["sha"]
        contenido = meta.get("content") or ""
        if contenido and meta.get("encoding") == "base64":
            return base64.b64decode(contenido), sha
        # Archivos de más de 1 MB: la API no trae el contenido, se pide en crudo.
        raw = leer_con_reintentos(self._http, self._url(), params={"ref": self.branch},
                                  headers={**self._headers, "Accept": "application/vnd.github.raw+json"})
        if raw.status_code != 200:
            raise error_http(raw, "descargar la base")
        if len(sha) == 40 and sha_git(raw.content) != sha:
            raise BaseNoDisponibleError("La base se descargó incompleta o cambió a mitad de la lectura. Reintente.")
        return raw.content, sha

    def sha_en_nube(self) -> str | None:
        """`sha` actual del archivo, o None si no existe."""
        r = leer_con_reintentos(self._http, self._url(), params={"ref": self.branch},
                                headers={**self._headers, "Accept": "application/vnd.github.object+json"})
        if r.status_code == 404:
            comprobar_repo(self._http, self.repo, self._headers)
            return None
        if r.status_code != 200:
            raise error_http(r, "comprobar la base")
        return r.json()["sha"]

    def save(self, data: bytes, sha: str | None, mensaje: str) -> str:
        mio = sha_git(data)
        body = {
            "message": mensaje,
            "content": base64.b64encode(data).decode("ascii"),
            "branch": self.branch,
        }
        for intento in range(_REINTENTOS_GUARDADO):
            if sha:
                body["sha"] = sha
            try:
                r = self._http.put(
                    self._url(),
                    json=body,
                    headers={**self._headers, "Accept": "application/vnd.github+json"},
                    timeout=_TIMEOUT,
                )
            except requests.RequestException as exc:
                self._sin_respuesta.add(mio)  # pudo llegar aunque no volvió la respuesta
                raise BaseNoDisponibleError(f"Sin conexión con GitHub: {exc}") from exc
            if r.status_code in (200, 201):
                self._sin_respuesta.clear()
                return r.json()["content"]["sha"]
            if r.status_code not in (409, 422):
                if r.status_code >= 500:
                    self._sin_respuesta.add(mio)
                raise error_http(r, "guardar la base")
            actual = self.sha_en_nube()
            if actual == mio:  # ese guardado sí había llegado
                self._sin_respuesta.clear()
                return mio
            if actual is not None and actual in self._sin_respuesta:
                sha = actual  # la nube tiene un envío nuestro anterior: se sigue encima de ese
            elif actual != (sha or None):
                raise ConflictoError("La base cambió en la nube desde la última lectura.")
            pausa_reintento(intento)
        raise BaseNoDisponibleError("El repositorio de datos está ocupado; el guardado se reintenta solo.")

    def descripcion(self) -> str:
        return f"GitHub privado ({self.repo})"


# ------------------------------------------------------------ (de)serializar
def tablas_vacias() -> dict[str, pd.DataFrame]:
    return {n: _normalizar(n, pd.DataFrame(columns=schema.columnas(n))) for n in schema.SHEET_NAMES}


def _normalizar(nombre: str, df: pd.DataFrame) -> pd.DataFrame:
    cols = schema.columnas(nombre)
    df = df.copy()
    for c in cols:
        if c not in df.columns:
            df[c] = None
    df = df[cols]
    enteras = schema.COLUMNAS_ENTERAS[nombre]
    for c in cols:
        if c in enteras:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).round().astype("int64")
        else:
            df[c] = df[c].astype(object).where(df[c].notna(), "").map(str).astype(object)
    return df.reset_index(drop=True)


def leer_libro(data: bytes | None) -> dict[str, pd.DataFrame]:
    if not data:
        return tablas_vacias()
    hojas = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=object, engine="openpyxl")
    tablas = {}
    for n in schema.SHEET_NAMES:
        tablas[n] = _normalizar(n, hojas.get(n, pd.DataFrame(columns=schema.columnas(n))))
    return tablas


def escribir_libro(tablas: dict[str, pd.DataFrame]) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for n in schema.SHEET_NAMES:
            _normalizar(n, tablas[n]).to_excel(xw, sheet_name=n, index=False)
    return buf.getvalue()


# ------------------------------------------------------------------- store
class Transaccion:
    """Copias de trabajo de las tablas dentro de una transacción."""

    def __init__(self, tablas: dict[str, pd.DataFrame]) -> None:
        self.tablas = {n: df.copy() for n, df in tablas.items()}

    def tabla(self, nombre: str) -> pd.DataFrame:
        return self.tablas[nombre]

    def reemplazar(self, nombre: str, df: pd.DataFrame) -> None:
        self.tablas[nombre] = _normalizar(nombre, df)

    def agregar(self, nombre: str, filas: list[dict]) -> None:
        if not filas:
            return
        nuevo = pd.DataFrame(filas, columns=schema.columnas(nombre))
        actual = self.tablas[nombre]
        base = [actual] if len(actual) else []
        self.tablas[nombre] = _normalizar(nombre, pd.concat([*base, nuevo], ignore_index=True))

    def siguiente_id(self, nombre: str, columna: str = "id") -> int:
        df = self.tablas[nombre]
        return int(df[columna].max()) + 1 if len(df) else 1


# Bases con guardado en segundo plano: si el servidor se apaga con orden, se publica lo que falte.
_ABIERTOS: weakref.WeakSet[Store] = weakref.WeakSet()


def guardar_pendientes(timeout: float = 20.0) -> bool:
    """Publica los cambios que aún no han llegado a la nube, en todas las bases. True si no quedó nada."""
    pendientes = [s for s in list(_ABIERTOS) if s.estado_sync().pendiente]
    limite = time.monotonic() + timeout
    for s in pendientes:
        s.apurar()  # todas a la vez, cada una en su hilo (al apagarse, Python ya no deja crear hilos nuevos)
    return all([s.esperar_guardado(max(0.1, limite - time.monotonic())) for s in pendientes])


atexit.register(guardar_pendientes)


@dataclass
class EstadoSync:
    pendiente: bool
    guardando: bool
    error: str | None
    en_conflicto: bool
    ultimo_guardado_utc: str | None


class Store:
    """Tablas en memoria + guardado en el backend.

    Con `guardar_en_segundo_plano=True` (lo que usa la app con GitHub) una
    transacción confirma en memoria al instante y un hilo publica la última
    versión en la nube. Varias ventas seguidas se agrupan en un solo
    guardado. Si la nube falla, se reintenta y la app muestra el aviso; si el
    archivo cambió por fuera (conflicto), no se sobrescribe sin permiso.

    `intervalo_minimo` (segundos) pone un tope a los guardados por hora: el primero tras un rato quieto sale
    al instante y los siguientes se agrupan hasta cumplirse el intervalo (30 s = máximo 120 guardados por
    hora). «Salir» y `esperar_guardado` lo saltan para no dejar nada pendiente.
    """

    def __init__(
        self, backend: Backend, guardar_en_segundo_plano: bool = False, intervalo_minimo: float = 0.0
    ) -> None:
        self.backend = backend
        self.segundo_plano = guardar_en_segundo_plano
        self._intervalo = max(0.0, intervalo_minimo)
        self._ultimo_envio = -1e12  # monotónico: hora del último intento de guardado
        self._apurar = threading.Event()
        self._lock = threading.RLock()
        self._tablas: dict[str, pd.DataFrame] | None = None
        self._sha: str | None = None
        self.version = 0
        self._version_guardada = 0
        self._mensajes: list[str] = []
        self._memo: dict[str, tuple[int, object]] = {}
        self._evento = threading.Event()
        self._hilo: threading.Thread | None = None
        self._guardando = False
        self._error: str | None = None
        self._conflicto = False
        self._ultimo_guardado: str | None = None
        if guardar_en_segundo_plano:
            _ABIERTOS.add(self)

    # ------------------------------------------------------------- lectura
    def cargar(self) -> None:
        with self._lock:
            data, sha = self.backend.load()
            self._tablas = leer_libro(data)
            self._sha = sha
            self.version += 1
            self._version_guardada = self.version
            self._conflicto = False
            self._error = None

    def _asegurar(self) -> dict[str, pd.DataFrame]:
        if self._tablas is None:
            self.cargar()
        assert self._tablas is not None
        return self._tablas

    def tabla(self, nombre: str) -> pd.DataFrame:
        """Tabla de solo lectura (no modificar en sitio; para cambiar datos use `transaction`)."""
        with self._lock:
            return self._asegurar()[nombre]

    def memo(self, clave: str, calcular):
        """Resultado calculado una sola vez por versión de la base (las pantallas no recalculan)."""
        with self._lock:
            guardado = self._memo.get(clave)
            if guardado and guardado[0] == self.version:
                return guardado[1]
            version = self.version
        valor = calcular()
        with self._lock:
            self._memo[clave] = (version, valor)
        return valor

    @property
    def sha(self) -> str | None:
        return self._sha

    # ------------------------------------------------------------ escritura
    @contextmanager
    def transaction(self, mensaje: str) -> Iterator[Transaccion]:
        with self._lock:
            if self._conflicto:
                raise ConflictoError("La base cambió fuera del programa. Resuélvalo en Ajustes antes de seguir.")
            tx = Transaccion(self._asegurar())
            yield tx
            nuevas = {n: _normalizar(n, df) for n, df in tx.tablas.items()}
            if self.segundo_plano:
                self._tablas = nuevas
                self.version += 1
                self._mensajes.append(mensaje)
                self._despertar()
                return
            data = escribir_libro(nuevas)
            try:
                nuevo_sha = self.backend.save(data, self._sha, mensaje)
            except ConflictoError:
                self.cargar()
                raise
            self._tablas = nuevas
            self._sha = nuevo_sha
            self.version += 1
            self._version_guardada = self.version

    def _despertar(self) -> None:
        if self._hilo is None or not self._hilo.is_alive():
            self._hilo = threading.Thread(target=self._trabajar, name="guardado-nube", daemon=True)
            self._hilo.start()
        self._evento.set()

    def _trabajar(self) -> None:
        espera = 0.0
        while True:
            self._evento.wait(timeout=espera or None)
            self._evento.clear()
            with self._lock:
                if self._version_guardada >= self.version or self._conflicto:
                    if self._version_guardada >= self.version:
                        espera = 0.0
                    continue
            self._respetar_intervalo()
            with self._lock:
                if self._version_guardada >= self.version or self._conflicto:
                    continue
                self._ultimo_envio = time.monotonic()
                version = self.version
                tablas = dict(self._tablas or {})
                sha = self._sha
                mensajes = self._mensajes
                self._mensajes = []
                self._guardando = True
            resumen = mensajes[0] if len(mensajes) == 1 else f"{len(mensajes)} cambios: " + "; ".join(mensajes[:5])
            try:
                data = escribir_libro(tablas)
                nuevo_sha = self.backend.save(data, sha, resumen[:200])
            except ConflictoError:
                with self._lock:
                    self._conflicto = True
                    self._guardando = False
                    self._mensajes = mensajes + self._mensajes
                    self._error = "La base en la nube cambió fuera del programa."
                continue
            except Exception as exc:  # noqa: BLE001 - red caída, GitHub caído: se reintenta
                with self._lock:
                    self._guardando = False
                    self._mensajes = mensajes + self._mensajes
                    self._error = f"No se pudo guardar en la nube; se reintenta solo. Detalle: {exc}"
                espera = min(max(espera * 2, 2.0), 60.0)
                continue
            with self._lock:
                self._sha = nuevo_sha
                self._version_guardada = max(self._version_guardada, version)
                self._guardando = False
                self._error = None
                self._ultimo_guardado = to_iso_utc(now_utc())
                espera = 0.0
                if self._version_guardada < self.version:
                    self._evento.set()

    def _respetar_intervalo(self) -> None:
        """Si el último guardado fue hace menos del intervalo, espera lo que falte (se corta con «apurar»)."""
        if self._intervalo <= 0:
            return
        falta = self._ultimo_envio + self._intervalo - time.monotonic()
        if falta > 0 and not self._apurar.is_set():
            self._apurar.wait(timeout=falta)

    def apurar(self) -> None:
        """Publica ya lo pendiente: se salta el intervalo y la espera entre reintentos."""
        self._apurar.set()
        self._evento.set()

    def esperar_guardado(self, timeout: float = 30.0) -> bool:
        """Espera a que la nube tenga la última versión. True si quedó guardado."""
        limite = time.monotonic() + timeout
        self.apurar()
        try:
            while time.monotonic() < limite:
                with self._lock:
                    if self._version_guardada >= self.version:
                        return True
                    if self._conflicto:
                        return False
                time.sleep(0.02)
            return False
        finally:
            self._apurar.clear()

    def estado_sync(self) -> EstadoSync:
        with self._lock:
            return EstadoSync(
                pendiente=self._version_guardada < self.version,
                guardando=self._guardando,
                error=self._error,
                en_conflicto=self._conflicto,
                ultimo_guardado_utc=self._ultimo_guardado,
            )

    def forzar_mi_version(self) -> None:
        """Tras un conflicto: publica la versión de esta app encima de la de la nube."""
        _, sha_remoto = self.backend.load()
        with self._lock:
            self._sha = sha_remoto
            self._conflicto = False
            self._error = None
            if self.segundo_plano:
                self._despertar()
                return
            data = escribir_libro(self._asegurar())
            self._sha = self.backend.save(data, sha_remoto, "Publica la versión de la app tras un conflicto")
            self._version_guardada = self.version

    def exportar(self) -> bytes:
        with self._lock:
            tablas = dict(self._asegurar())
        return escribir_libro(tablas)
