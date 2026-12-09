from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca
from apps.sanidad.models import EventoSanitario

from . import servicios
from .models import ProduccionLeche


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class ProduccionTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Producción")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.vaca = hacer_animal(self.empresa, self.norte, "V-1", sexo="hembra")
        self.toro = hacer_animal(self.empresa, self.norte, "T-1", sexo="macho")
        self.hoy = timezone.localdate()

    def registrar(self, usuario, litros="12.5", dias_atras=0, **extra):
        datos = {
            "animal": self.vaca.pk, "fecha": (self.hoy - timedelta(days=dias_atras)).isoformat(),
            "jornada": "manana", "litros": litros,
        }
        datos.update(extra)
        self.client.force_login(usuario)
        return self.client.post(url("produccion:crear", self.empresa), datos)

    def test_registrar_un_ordeno(self):
        self.assertRedirects(self.registrar(self.propietario.usuario), url("produccion:lista", self.empresa))
        registro = ProduccionLeche.objects.get()
        self.assertEqual((registro.litros, registro.empresa), (Decimal("12.50"), self.empresa))

    def test_un_ordeno_por_vaca_dia_y_jornada(self):
        self.registrar(self.propietario.usuario)
        self.assertEqual(self.registrar(self.propietario.usuario, litros="8").status_code, 200)
        self.assertEqual(self.registrar(self.propietario.usuario, litros="8", jornada="tarde").status_code, 302)
        self.assertEqual(ProduccionLeche.objects.count(), 2)

    def test_datos_invalidos(self):
        for litros in ("0", "-2", "151", "abc"):
            with self.subTest(litros=litros):
                self.assertEqual(self.registrar(self.propietario.usuario, litros=litros).status_code, 200)
        self.assertEqual(self.registrar(self.propietario.usuario, animal=self.toro.pk).status_code, 200)  # un macho
        self.assertFalse(ProduccionLeche.objects.exists())

    def test_el_modelo_exige_hembra(self):
        with self.assertRaises(ValidationError):
            ProduccionLeche.objects.create(empresa=self.empresa, animal=self.toro, fecha=self.hoy, litros=5)

    def test_trabajador_registra_pero_no_edita(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.assertEqual(self.registrar(trabajador.usuario).status_code, 302)
        registro = ProduccionLeche.objects.get()
        self.client.force_login(trabajador.usuario)
        pagina = self.client.get(url("produccion:lista", self.empresa))
        self.assertContains(pagina, "Registrar ordeño")
        self.assertNotContains(pagina, "/editar/")
        self.assertEqual(self.client.get(url("produccion:editar", self.empresa, pk=registro.pk)).status_code, 403)

    def test_roles_sin_acceso(self):
        for rol in (Rol.VETERINARIO, Rol.FINANCIERO):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            self.assertEqual(self.client.get(url("produccion:lista", self.empresa)).status_code, 403)
            self.assertEqual(self.registrar(miembro.usuario).status_code, 403)

    def test_alcance_por_finca_y_empresa(self):
        sur = hacer_animal(self.empresa, self.sur, "V-SUR", sexo="hembra")
        ProduccionLeche.objects.create(empresa=self.empresa, animal=sur, fecha=self.hoy, litros=9)
        otra, _ = hacer_empresa("Otra")
        ajena = hacer_animal(otra, hacer_finca(otra), "V-AJENA", sexo="hembra")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.assertEqual(self.registrar(mayordomo.usuario, animal=sur.pk).status_code, 200)
        self.assertEqual(self.registrar(mayordomo.usuario, animal=ajena.pk).status_code, 200)
        self.assertEqual(self.registrar(mayordomo.usuario).status_code, 302)
        pagina = self.client.get(url("produccion:lista", self.empresa))
        self.assertContains(pagina, ">V-1</a>")
        self.assertNotContains(pagina, "V-SUR")
        resumen = servicios.resumen_de_produccion(mayordomo, 7)
        self.assertEqual(resumen["total"], Decimal("12.50"))

    def test_resumen_calcula_totales_y_promedios(self):
        otra_vaca = hacer_animal(self.empresa, self.norte, "V-2", sexo="hembra")
        for animal, dias, litros in ((self.vaca, 0, 10), (self.vaca, 1, 14), (otra_vaca, 0, 6), (self.vaca, 40, 99)):
            ProduccionLeche.objects.create(empresa=self.empresa, animal=animal, fecha=self.hoy - timedelta(days=dias), litros=litros)
        resumen = servicios.resumen_de_produccion(self.propietario, 30)
        self.assertEqual(resumen["total"], Decimal("30"))  # el de hace 40 días queda fuera
        self.assertEqual(resumen["dias_con_datos"], 2)
        self.assertEqual(resumen["promedio_diario"], 15.0)
        primera = resumen["vacas"][0]
        self.assertEqual((primera["animal__numero_arete"], primera["total"], primera["dias"], primera["promedio"]), ("V-1", Decimal("24"), 2, 12.0))
        self.assertEqual(len(resumen["serie"]), 30)

    def test_barras_de_grafica(self):
        self.assertIsNone(servicios.barras_de_grafica([(self.hoy, 0)]))
        grafica = servicios.barras_de_grafica([(self.hoy, Decimal("5")), (self.hoy + timedelta(days=1), Decimal("10"))])
        self.assertEqual(len(grafica["barras"]), 2)
        self.assertGreater(grafica["barras"][1]["alto"], grafica["barras"][0]["alto"])

    def test_vista_de_resumen(self):
        ProduccionLeche.objects.create(empresa=self.empresa, animal=self.vaca, fecha=self.hoy, litros=20)
        self.client.force_login(self.propietario.usuario)
        pagina = self.client.get(url("produccion:resumen", self.empresa), {"dias": "7"})
        self.assertContains(pagina, "<svg")
        self.assertContains(pagina, ">V-1</a>")
        self.assertEqual(self.client.get(url("produccion:resumen", self.empresa), {"dias": "abc"}).status_code, 200)
        self.assertEqual(self.client.get(url("produccion:resumen", self.empresa), {"dias": "9999"}).status_code, 200)

    def test_avisa_si_la_vaca_esta_en_retiro(self):
        EventoSanitario.objects.create(
            empresa=self.empresa, animal=self.vaca, tipo="tratamiento", fecha=self.hoy - timedelta(days=1),
            diagnostico="Mastitis", periodo_retiro_dias=4,
        )
        self.client.force_login(self.propietario.usuario)
        datos = {"animal": self.vaca.pk, "fecha": self.hoy.isoformat(), "jornada": "manana", "litros": "10"}
        respuesta = self.client.post(url("produccion:crear", self.empresa), datos, follow=True)
        self.assertContains(respuesta, "periodo de retiro")
        self.assertEqual(ProduccionLeche.objects.count(), 1)  # se guarda, solo se avisa
