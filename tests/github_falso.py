"""GitHub de mentira para las pruebas: se porta como la API de contenidos con varios negocios en un repositorio."""
from __future__ import annotations

import base64
import threading
import time

import requests

from core.storage import sha_git


class Respuesta:
    def __init__(self, codigo: int, cuerpo=None, contenido: bytes = b"", cabeceras: dict | None = None) -> None:
        self.status_code, self._cuerpo, self.content = codigo, cuerpo, contenido
        self.headers = cabeceras or {}

    def json(self):
        return self._cuerpo


class GitHubFalso:
    """Un repositorio en memoria. Dos escrituras a la vez en la misma rama chocan (409), como en GitHub."""

    def __init__(self, repo: str = "u/datos", demora: float = 0.0) -> None:
        self.archivos: dict[str, bytes] = {}
        self.demora = demora
        self.visible = True  # False: el token venció o perdió el permiso (GitHub responde 404 a todo)
        self.choques = 0  # próximos guardados que chocan con otro negocio
        self.perder_respuesta = 0  # próximos guardados que sí quedan pero cuya respuesta se pierde
        self.rechazos = 0
        self._raiz = f"https://api.github.com/repos/{repo}"
        self._rama = threading.Lock()

    def _ruta(self, url: str) -> str:
        return url.removeprefix(self._raiz + "/contents/").strip("/")

    def get(self, url, params=None, headers=None, timeout=None):
        if not self.visible:
            return Respuesta(404)
        if url == self._raiz:
            return Respuesta(200, {"private": True})
        ruta = self._ruta(url)
        if ruta in self.archivos:
            data = self.archivos[ruta]
            if "raw" in headers["Accept"]:
                return Respuesta(200, contenido=data)
            return Respuesta(200, {"sha": sha_git(data), "content": base64.b64encode(data).decode(),
                                   "encoding": "base64"})
        hijos = [r for r in self.archivos if r.startswith(ruta + "/") and "/" not in r[len(ruta) + 1:]]
        if hijos:
            return Respuesta(200, [{"type": "file", "path": r, "sha": sha_git(self.archivos[r])} for r in hijos])
        return Respuesta(404)

    def _escribir(self, url, json, aplicar):
        if not self.visible:
            return Respuesta(404)
        ruta = self._ruta(url)
        if self.choques:
            self.choques -= 1
            return Respuesta(409)
        if not self._rama.acquire(blocking=False):  # otro commit en curso en la misma rama
            self.rechazos += 1
            return Respuesta(409)
        try:
            time.sleep(self.demora)
            actual = sha_git(self.archivos[ruta]) if ruta in self.archivos else None
            if json.get("sha") != actual:
                return Respuesta(422 if actual and not json.get("sha") else 409)
            return aplicar(ruta)
        finally:
            self._rama.release()

    def put(self, url, json=None, headers=None, timeout=None):
        def aplicar(ruta):
            data = base64.b64decode(json["content"])
            self.archivos[ruta] = data
            if self.perder_respuesta:
                self.perder_respuesta -= 1
                raise requests.Timeout("sin respuesta")
            return Respuesta(200, {"content": {"sha": sha_git(data)}})

        return self._escribir(url, json, aplicar)

    def delete(self, url, json=None, headers=None, timeout=None):
        def aplicar(ruta):
            del self.archivos[ruta]
            return Respuesta(200)

        if self.visible and self._ruta(url) not in self.archivos:
            return Respuesta(404)
        return self._escribir(url, json, aplicar)
