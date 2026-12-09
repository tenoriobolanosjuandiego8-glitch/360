from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca

from . import servicios
from .models import Pesaje


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class PesajesTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Pesajes")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.animal = hacer_animal(self.empresa, self.norte, "P-1")
        self.hoy = timezone.localdate()

    def crear(self, usuario, peso="250.5", dias_atras=0, animal=None):
        self.client.force_login(usuario)
        return self.client.post(url("pesajes:crear", self.empresa), {
            "animal": (animal or self.animal).pk, "peso_kg": peso,
            "fecha": (self.hoy - timedelta(days=dias_atras)).isoformat(),
        })

    def test_registrar_un_peso(self):
        self.assertRedirects(self.crear(self.propietario.usuario), url("pesajes:lista", self.empresa))
        pesaje = Pesaje.objects.get()
        self.assertEqual((pesaje.peso_kg, pesaje.empresa, pesaje.registrado_por), (Decimal("250.50"), self.empresa, self.propietario.usuario))

    def test_un_solo_pesaje_por_animal_y_dia(self):
        self.crear(self.propietario.usuario)
        self.assertEqual(self.crear(self.propietario.usuario, peso="260").status_code, 200)
        self.assertEqual(Pesaje.objects.count(), 1)
        self.assertEqual(self.crear(self.propietario.usuario, peso="260", dias_atras=1).status_code, 302)

    def test_pesos_invalidos(self):
        for peso in ("0", "-5", "3000", "abc", ""):
            with self.subTest(peso=peso):
                self.assertEqual(self.crear(self.propietario.usuario, peso=peso).status_code, 200)
        self.assertEqual(self.crear(self.propietario.usuario, dias_atras=-2).status_code, 200)  # futuro
        self.assertFalse(Pesaje.objects.exists())

    def test_roles(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.assertEqual(self.crear(trabajador.usuario).status_code, 302)  # pesar es trabajo de campo
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.client.force_login(financiero.usuario)
        self.assertEqual(self.client.get(url("pesajes:lista", self.empresa)).status_code, 403)
        self.assertEqual(self.crear(financiero.usuario, dias_atras=3).status_code, 403)

    def test_alcance_por_finca(self):
        sur_animal = hacer_animal(self.empresa, self.sur, "P-SUR")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.assertEqual(self.crear(mayordomo.usuario, animal=sur_animal).status_code, 200)
        Pesaje.objects.create(empresa=self.empresa, animal=sur_animal, peso_kg=300, fecha=self.hoy)
        self.client.force_login(mayordomo.usuario)
        self.assertNotContains(self.client.get(url("pesajes:lista", self.empresa)), "P-SUR")
        self.assertEqual(self.client.get(url("pesajes:historial", self.empresa, pk=sur_animal.pk)).status_code, 404)

    def test_otra_empresa(self):
        otra, propietario_ajeno = hacer_empresa("Otra")
        ajeno = hacer_animal(otra, hacer_finca(otra), "AJ-P")
        self.assertEqual(self.crear(self.propietario.usuario, animal=ajeno).status_code, 200)
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.get(url("pesajes:historial", self.empresa, pk=self.animal.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("pesajes:historial", otra, pk=self.animal.pk)).status_code, 404)
        self.assertFalse(Pesaje.objects.exists())

    def test_editar_no_cambia_el_animal(self):
        self.crear(self.propietario.usuario)
        pesaje = Pesaje.objects.get()
        otro = hacer_animal(self.empresa, self.norte, "P-2")
        self.client.post(url("pesajes:editar", self.empresa, pk=pesaje.pk), {
            "animal": otro.pk, "peso_kg": "255", "fecha": self.hoy.isoformat(),
        })
        pesaje.refresh_from_db()
        self.assertEqual((pesaje.animal, pesaje.peso_kg), (self.animal, Decimal("255.00")))

    def test_ganancia_diaria(self):
        base = self.hoy - timedelta(days=60)
        for dias, peso in ((0, 100), (30, 130), (60, 145)):
            Pesaje.objects.create(empresa=self.empresa, animal=self.animal, peso_kg=peso, fecha=base + timedelta(days=dias))
        filas = servicios.historial_de_animal(self.animal)
        self.assertIsNone(filas[0]["gdp"])
        self.assertEqual((filas[1]["diferencia"], filas[1]["dias"], filas[1]["gdp"]), (Decimal("30.00"), 30, Decimal("1000")))
        self.assertEqual(filas[2]["gdp"], Decimal("500"))
        resumen = servicios.resumen_de_ganancia(filas)
        self.assertEqual((resumen["total"], resumen["dias"], resumen["gdp"]), (Decimal("45.00"), 60, Decimal("750")))

    def test_grafica(self):
        self.assertIsNone(servicios.puntos_de_grafica([]))
        for dias, peso in ((10, 100), (0, 120)):
            Pesaje.objects.create(empresa=self.empresa, animal=self.animal, peso_kg=peso, fecha=self.hoy - timedelta(days=dias))
        grafica = servicios.puntos_de_grafica(servicios.historial_de_animal(self.animal))
        self.assertEqual(len(grafica["puntos"]), 2)
        self.assertGreater(grafica["puntos"][0]["y"], grafica["puntos"][1]["y"])  # el más pesado queda arriba

    def test_historial_y_detalle_del_animal(self):
        Pesaje.objects.create(empresa=self.empresa, animal=self.animal, peso_kg=100, fecha=self.hoy - timedelta(days=10))
        Pesaje.objects.create(empresa=self.empresa, animal=self.animal, peso_kg=110, fecha=self.hoy)
        self.client.force_login(self.propietario.usuario)
        historial = self.client.get(url("pesajes:historial", self.empresa, pk=self.animal.pk))
        self.assertContains(historial, "1000 g/día")
        self.assertContains(historial, "<svg")
        detalle = self.client.get(url("ganaderia:detalle", self.empresa, pk=self.animal.pk))
        self.assertContains(detalle, "110")

    def test_el_detalle_oculta_bloques_sin_permiso(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.client.force_login(trabajador.usuario)
        pagina = self.client.get(url("ganaderia:detalle", self.empresa, pk=self.animal.pk))
        self.assertContains(pagina, "<h2>Peso</h2>")
        self.assertNotContains(pagina, "<h2>Sanidad</h2>")
        self.assertNotContains(pagina, "<h2>Reproducción</h2>")
