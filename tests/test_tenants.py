"""Varios negocios en una app: registro, claves con hash y un Excel por negocio."""
import json

import pytest

from core import demo, tenants
from core.storage import ConflictoError, MemoryBackend


def _dir() -> tenants.Directorio:
    return tenants.Directorio(MemoryBackend())


def test_slugify_quita_tildes_y_simbolos():
    assert tenants.slugify("Perfumería Doña Ana!") == "perfumeria-dona-ana"
    assert tenants.slugify("  --  ") == ""
    assert len(tenants.slugify("a" * 80)) <= 40


@pytest.mark.parametrize("malo", ["", "Con Espacio", "../x", "a/b", "-x", "x-", "a" * 41, "admin", "demo"])
def test_slug_invalido_o_reservado(malo):
    with pytest.raises(tenants.NegocioError):
        tenants.validar_slug(malo)


def test_ruta_del_excel_es_por_negocio_y_no_toca_la_base_principal():
    n = tenants.Negocio("ana", "Ana")
    assert n.carpeta == "negocios/ana" and n.ruta == "negocios/ana.xlsx"  # .ruta = formato anterior, solo lectura
    assert tenants.RUTA_REGISTRO.startswith("negocios/") and "SAVA_STOCK_DB" not in n.carpeta


def test_hash_de_clave():
    h = tenants.hashear("clave-segura-1")
    assert h.startswith("pbkdf2$") and "clave-segura-1" not in h
    assert tenants.verificar("clave-segura-1", h) and not tenants.verificar("otra-clave-1", h)
    assert h != tenants.hashear("clave-segura-1")  # sal distinta cada vez
    assert not tenants.verificar("x", "") and not tenants.verificar("", h)
    assert not tenants.verificar("x", "pbkdf2$no$es$valido$nada") and not tenants.verificar("x", "pbkdf2$1$zz$00")


@pytest.mark.parametrize("mala", ["corta", "x" * 65, " con-borde-1", "con-borde-1 ", "        "])
def test_clave_invalida(mala):
    with pytest.raises(tenants.NegocioError):
        tenants.validar_clave(mala)


def test_clave_generada_es_valida_y_distinta():
    a, b = tenants.generar_clave(), tenants.generar_clave()
    assert a != b and tenants.validar_clave(a) == a and not set(a) & set("0OIl1")


def test_crear_negocio_guarda_hash_y_devuelve_la_clave_una_vez():
    d = _dir()
    n, clave = d.crear("Perfumería Ana", "", demo.PERFIL_ESTANCO)
    assert n.slug == "perfumeria-ana" and n.perfil == "estanco" and not n.es_demo
    assert tenants.verificar(clave, n.clave_hash)
    guardado = json.loads(d._backend.load()[0])
    assert clave not in json.dumps(guardado)  # en el registro solo queda el hash


def test_el_registro_sobrevive_a_un_directorio_nuevo():
    b = MemoryBackend()
    d1 = tenants.Directorio(b)
    d1.crear("Ana", "ana", "general", "clave-de-ana-1")
    d2 = tenants.Directorio(b)
    assert d2.obtener("ANA").nombre == "Ana" and [n.slug for n in d2.listar()] == ["ana"]


def test_no_deja_repetir_ni_usar_reservados_ni_perfil_raro():
    d = _dir()
    d.crear("Ana", "ana", "general")
    for nombre, slug, perfil in [("Otra", "ana", "general"), ("X", "admin", "general"), ("Y", "y", "joyeria"),
                                 ("", "z", "general"), ("N" * 61, "n", "general")]:
        with pytest.raises(tenants.NegocioError):
            d.crear(nombre, slug, perfil)
    assert len(d.listar()) == 1


def test_obtener_demos_y_desconocidos():
    d = _dir()
    assert tenants.DEMOS == {}  # la demo de Stock es la app principal
    assert d.obtener("nadie") is None and d.obtener("") is None


def test_obtener_recarga_si_otro_proceso_lo_creo():
    b = MemoryBackend()
    d1, d2 = tenants.Directorio(b), tenants.Directorio(b)
    d2.crear("Ana", "ana", "general")
    assert d1.obtener("ana") is not None


def test_nueva_clave():
    d = _dir()
    n, vieja = d.crear("Ana", "ana", "general")
    nueva = d.nueva_clave("ana")
    actual = d.obtener("ana")
    assert tenants.verificar(nueva, actual.clave_hash) and not tenants.verificar(vieja, actual.clave_hash)
    assert tenants.verificar("mi-clave-nueva-9", tenants.Negocio(**{**actual.__dict__, "clave_hash": hashed(d, "ana", "mi-clave-nueva-9")}).clave_hash)
    with pytest.raises(tenants.NegocioError):
        d.nueva_clave("fantasma")
    with pytest.raises(tenants.NegocioError):
        d.nueva_clave("ana", "corta")


def hashed(d, slug, clave):
    d.nueva_clave(slug, clave)
    return d.obtener(slug).clave_hash


class _ConflictoUnaVez(MemoryBackend):
    """El primer guardado falla como si otro hubiera escrito a la vez."""

    def __init__(self) -> None:
        super().__init__()
        self.falla = False

    def save(self, data, sha, mensaje):
        if self.falla:
            self.falla = False
            raise ConflictoError("simulado")
        return super().save(data, sha, mensaje)


def test_conflicto_se_reintenta_con_lo_ultimo_guardado():
    b = _ConflictoUnaVez()
    d = tenants.Directorio(b)
    b.falla = True
    n, _ = d.crear("Ana", "ana", "general")
    assert tenants.Directorio(b).obtener("ana") == n


class _SiempreConflicto(MemoryBackend):
    def save(self, data, sha, mensaje):
        raise ConflictoError("siempre")


def test_conflicto_persistente_avisa():
    d = tenants.Directorio(_SiempreConflicto())
    with pytest.raises(tenants.NegocioError, match="al mismo tiempo"):
        d.crear("Ana", "ana", "general")
