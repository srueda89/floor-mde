"""Pruebas de calidad de datos y de --sin-guardar. Solo stdlib, sin red:

    python -I -m unittest discover -s tests -v
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
import arriendos as A  # noqa: E402

CFG = A.cargar_config()


def aviso(**kw):
    base = dict(id="prueba:1", fuente="fincaraiz", url="https://example.com/1", titulo="Apartamento en arriendo",
                tipo="apartamento", zona="El Poblado", barrio="El Poblado", canon=3000000, total=3000000,
                area=80.0, habs=2, admin_nota="precio con admin (portal)", features=[])
    base.update(kw)
    return A.registro(**base)


class SanearDatos(unittest.TestCase):
    c = CFG["criterios"]

    def test_habitacion_de_coliving_se_descarta(self):
        # caso real del 30/12: salía primero con 5★ (fincaraiz:10622035)
        r = aviso(total=1250000, canon=1250000, area=147.0, habs=9)
        self.assertEqual(A.sanear_datos(r, self.c), "precio o área imposible")
        self.assertIsNone(r["habs"])
        self.assertEqual(r["habs_dudosa"], 9)

    def test_precio_de_relleno_se_descarta(self):
        r = aviso(total=1111111, canon=1111111, area=117.0)
        self.assertEqual(A.sanear_datos(r, self.c), "precio o área imposible")

    def test_area_absurda_se_borra_sin_descartar(self):
        r = aviso(total=3700000, canon=3700000, area=752.0)
        self.assertIsNone(A.sanear_datos(r, self.c))
        self.assertIsNone(r["area"])
        self.assertEqual(r["area_dudosa"], 752.0)

    def test_aviso_normal_no_cambia(self):
        r = aviso()
        antes = dict(r)
        self.assertIsNone(A.sanear_datos(r, self.c))
        self.assertEqual(r, antes)

    def test_casas_y_airbnb_no_se_tocan(self):
        for kw in (dict(tipo="casa"), dict(fuente="airbnb")):
            r = aviso(total=1000000, canon=1000000, area=600.0, habs=12, **kw)
            self.assertIsNone(A.sanear_datos(r, self.c))
            self.assertEqual((r["area"], r["habs"]), (600.0, 12))

    def test_filtros_finales_cuenta_el_descarte(self):
        cfg = copy.deepcopy(CFG)
        malo = aviso(id="x:1", total=1250000, canon=1250000, area=147.0, habs=9, min_carro=5)
        pasan, desc = A.filtros_finales([malo], cfg)
        self.assertEqual(pasan, [])
        self.assertEqual(desc, {"precio o área imposible": 1})


class AdminEstimada(unittest.TestCase):
    def test_estima_solo_si_no_se_informa(self):
        sin = aviso(id="a", admin_nota="admin no informada", canon=4000000, total=4000000)
        incluida = aviso(id="b", admin_nota="precio con admin (portal)")
        con = aviso(id="c", admin=300000, total=3300000, admin_nota="")
        A.admin_estimada([sin, incluida, con], CFG)
        pct = CFG["preferencias"]["admin_estimada_pct"]
        self.assertEqual(sin["admin_est"], int(round(4000000 * pct, -4)))
        self.assertEqual(sin["total_est"], 4000000 + sin["admin_est"])
        self.assertIsNone(incluida["total_est"])
        self.assertIsNone(con["total_est"])

    def test_porcentaje_cero_lo_apaga(self):
        cfg = copy.deepcopy(CFG)
        cfg["preferencias"]["admin_estimada_pct"] = 0
        r = aviso(admin_nota="admin no informada")
        A.admin_estimada([r], cfg)
        self.assertIsNone(r["total_est"])

    def test_sin_admin_ya_no_gana_puntaje(self):
        # mismo canon: el que no informa admin no puede quedar por encima del que la trae incluida en el precio
        sin = aviso(id="a", admin_nota="admin no informada", canon=4200000, total=4200000, min_carro=10)
        incluida = aviso(id="b", admin_nota="precio con admin (portal)", canon=4200000, total=4200000, min_carro=10)
        A.admin_estimada([sin, incluida], CFG)
        self.assertLess(A.puntaje(sin, CFG), A.puntaje(incluida, CFG))


class ZonaPorBarrio(unittest.TestCase):
    def test_barrio_de_otra_zona_manda(self):
        r = aviso(zona="El Poblado", barrio="Calasanz")
        self.assertEqual(A.zona_por_barrio([r]), 1)
        self.assertEqual(r["zona"], "La América / Floresta")
        self.assertEqual(r["zona_portal"], "El Poblado")

    def test_otra_con_municipio_de_barrio(self):
        r = aviso(zona="Otra", barrio="Itagüí", fuente="puntopropiedad")
        A.zona_por_barrio([r])
        self.assertEqual(r["zona"], "Itagüí")

    def test_municipios_airbnb_y_barrio_desconocido_quedan(self):
        avs = [aviso(zona="Envigado", barrio="Calasanz"), aviso(zona="Medellin", barrio="Calasanz", fuente="airbnb"),
               aviso(zona="Belén", barrio="Un barrio que no existe")]
        self.assertEqual(A.zona_por_barrio(avs), 0)
        self.assertEqual([r["zona"] for r in avs], ["Envigado", "Medellin", "Belén"])

    def test_es_idempotente(self):
        r = aviso(zona="El Poblado", barrio="Calasanz")
        A.zona_por_barrio([r])
        self.assertEqual(A.zona_por_barrio([r]), 0)
        self.assertEqual(r["zona_portal"], "El Poblado")


class MetaPublica(unittest.TestCase):
    def test_quita_la_clave_sin_tocar_el_original(self):
        meta = {"fecha": "hoy", "mapa": {"clave": "secreta", "claro": "https://tiles"}}
        pub = A.meta_publica(meta)
        self.assertNotIn("clave", pub["mapa"])
        self.assertEqual(pub["mapa"]["claro"], "https://tiles")
        self.assertEqual(meta["mapa"]["clave"], "secreta")


class SinGuardar(unittest.TestCase):
    """--sin-guardar no debe pisar reportes/ultimo.html ni ultimo.csv (antes los dejaba con solo la fuente probada)."""

    def test_no_pisa_el_reporte(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        data, rep = os.path.join(tmp, "data"), os.path.join(tmp, "reportes")
        os.makedirs(rep)
        for n in ("ultimo.html", "ultimo.csv"):
            with open(os.path.join(rep, n), "w", encoding="utf-8") as f:
                f.write("REPORTE BUENO")

        def falsa(fcfg, crit):
            yield aviso(id="houm:1", fuente="houm", min_carro=10)

        sin_red = lambda *a, **k: None  # noqa: E731
        cfg = copy.deepcopy(CFG)
        cfg["fuentes"]["houm"]["activa"] = True
        with mock.patch.multiple(A, DATA=data, REPORTES=rep, FUENTES={"houm": falsa},
                                 cargar_config=lambda: copy.deepcopy(cfg), enriquecer=sin_red,
                                 rescatar_favoritos=sin_red, asignar_distancias=sin_red, verificar_ubicacion=sin_red,
                                 tiempos_ruta=sin_red, fichas_airbnb=lambda avs, c: (avs, {})), \
                mock.patch.object(sys, "argv", ["arriendos.py", "--solo", "houm", "--sin-guardar"]):
            A.main()
        for n in ("ultimo.html", "ultimo.csv"):
            with open(os.path.join(rep, n), encoding="utf-8") as f:
                self.assertEqual(f.read(), "REPORTE BUENO", n)
        self.assertTrue(any(n.endswith(".prueba.html") for n in os.listdir(rep)))
        self.assertFalse(os.path.exists(os.path.join(data, "vistos.json")))


if __name__ == "__main__":
    unittest.main()
