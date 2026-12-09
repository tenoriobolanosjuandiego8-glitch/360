from django.test import TestCase
from django.urls import reverse

from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_empresa

from .models import Partida, Puntaje
from . import servicios


def url(nombre, empresa):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug})


class JuegoTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Juego")

    def test_todos_los_roles_pueden_jugar(self):
        for rol in (Rol.ADMINISTRADOR, Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR, Rol.FINANCIERO):
            m = agregar_miembro(self.empresa, rol)
            self.client.force_login(m.usuario)
            self.assertEqual(self.client.get(url("juego:jugar", self.empresa)).status_code, 200, rol)
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.client.get(url("juego:jugar", self.empresa)).status_code, 200)

    def test_guardar_y_record(self):
        self.client.force_login(self.propietario.usuario)
        r = self.client.post(url("juego:puntaje", self.empresa), {"puntos": "120", "nivel": "3"}).json()
        self.assertTrue(r["record"])
        r = self.client.post(url("juego:puntaje", self.empresa), {"puntos": "80", "nivel": "2"}).json()
        self.assertFalse(r["record"])
        self.assertEqual(r["mejor"], 120)
        self.assertEqual(r["ranking"][0]["puntos"], 120)

    def test_puntos_absurdos_se_acotan_y_basura_se_rechaza(self):
        self.client.force_login(self.propietario.usuario)
        r = self.client.post(url("juego:puntaje", self.empresa), {"puntos": "999999999", "nivel": "1"}).json()
        self.assertEqual(r["puntos"], Puntaje.MAXIMO_PUNTOS)
        self.assertEqual(self.client.post(url("juego:puntaje", self.empresa), {"puntos": "abc"}).status_code, 400)

    def test_ranking_aislado_por_empresa(self):
        otra, ajeno = hacer_empresa("Otra")
        servicios.guardar_partida(otra, ajeno.usuario, 500, 5)
        servicios.guardar_partida(self.empresa, self.propietario.usuario, 40, 1)
        self.assertEqual([f["puntos"] for f in servicios.ranking(self.empresa)], [40])
        self.client.force_login(ajeno.usuario)
        self.assertEqual(self.client.post(url("juego:puntaje", self.empresa), {"puntos": "5"}).status_code, 404)

    def test_solo_post_para_guardar(self):
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.client.get(url("juego:puntaje", self.empresa)).status_code, 405)


class HaciendaTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Hacienda")

    def guardar(self, estado, empresa=None):
        import json
        return self.client.post(url("juego:hacienda_guardar", empresa or self.empresa), {"estado": json.dumps(estado)})

    def test_todos_los_roles_abren_el_juego(self):
        for rol in (Rol.ADMINISTRADOR, Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR, Rol.FINANCIERO):
            m = agregar_miembro(self.empresa, rol)
            self.client.force_login(m.usuario)
            self.assertEqual(self.client.get(url("juego:hacienda", self.empresa)).status_code, 200, rol)

    def test_guardar_y_recuperar(self):
        self.client.force_login(self.propietario.usuario)
        r = self.guardar({"totalGanado": 1500, "vacas": 7, "logros": ["primera"]})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["patrimonio"], 1500)
        self.assertEqual(servicios.cargar_partida(self.empresa, self.propietario.usuario)["vacas"], 7)
        self.guardar({"totalGanado": 2500, "vacas": 9})  # actualiza, no duplica
        self.assertEqual(Partida.objects.filter(empresa=self.empresa).count(), 1)
        self.assertEqual(servicios.ranking_hacienda(self.empresa)[0]["puntos"], 2500)

    def test_estado_hostil_se_limpia_o_rechaza(self):
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.client.post(url("juego:hacienda_guardar", self.empresa), {"estado": "no es json"}).status_code, 400)
        self.assertEqual(self.client.post(url("juego:hacienda_guardar", self.empresa), {"estado": "[1,2]"}).status_code, 400)
        r = self.guardar({"totalGanado": 10 ** 30, "vacas": -5, "hack": "<script>", "logros": [1, "ok"]})
        self.assertEqual(r.status_code, 200)
        estado = servicios.cargar_partida(self.empresa, self.propietario.usuario)
        self.assertNotIn("hack", estado)
        self.assertEqual(estado["totalGanado"], 0)  # valor absurdo descartado
        self.assertEqual(estado["vacas"], 0)
        self.assertEqual(estado["logros"], ["ok"])

    def test_ranking_aislado_por_empresa(self):
        otra, ajeno = hacer_empresa("Otra hacienda")
        servicios.guardar_hacienda(otra, ajeno.usuario, servicios.limpiar_estado({"totalGanado": 9999}))
        servicios.guardar_hacienda(self.empresa, self.propietario.usuario, servicios.limpiar_estado({"totalGanado": 10}))
        self.assertEqual([f["puntos"] for f in servicios.ranking_hacienda(self.empresa)], [10])
        self.client.force_login(ajeno.usuario)
        self.assertEqual(self.guardar({"totalGanado": 5}, self.empresa).status_code, 404)
