from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.finanzas.models import Transaccion
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca
from apps.produccion.models import ProduccionLeche

from .servicios import datos_del_panel


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class PanelTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Panel")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.hoy = timezone.localdate()
        self.vaca_norte = hacer_animal(self.empresa, self.norte, "N1", sexo="hembra")
        self.vaca_sur = hacer_animal(self.empresa, self.sur, "S1", sexo="hembra")
        self.dueno = self.empresa.membresias.get(usuario=self.propietario.usuario)

    def test_bloques_segun_rol(self):
        self.assertEqual(
            set(datos_del_panel(self.dueno)),
            {"alertas", "animales", "produccion", "reproduccion", "sanidad", "inventario", "finanzas", "tareas"},
        )
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.assertNotIn("finanzas", datos_del_panel(trabajador))
        self.assertNotIn("sanidad", datos_del_panel(trabajador))
        self.assertIn("produccion", datos_del_panel(trabajador))
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.assertIn("finanzas", datos_del_panel(financiero))
        self.assertNotIn("animales", datos_del_panel(financiero))

    def test_alcance_por_finca(self):
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.assertEqual(datos_del_panel(self.dueno)["animales"]["total"], 2)
        self.assertEqual(datos_del_panel(mayordomo)["animales"]["total"], 1)
        ProduccionLeche.objects.create(empresa=self.empresa, animal=self.vaca_norte, fecha=self.hoy, jornada="manana", litros=Decimal("10"))
        ProduccionLeche.objects.create(empresa=self.empresa, animal=self.vaca_sur, fecha=self.hoy, jornada="manana", litros=Decimal("30"))
        self.assertEqual(datos_del_panel(mayordomo)["produccion"]["total"], 10)
        self.assertEqual(datos_del_panel(self.dueno)["produccion"]["total"], 40)

    def test_no_cuenta_otra_empresa(self):
        otra, _ = hacer_empresa("Otra")
        hacer_animal(otra, hacer_finca(otra, "X"), "X1")
        self.assertEqual(datos_del_panel(self.dueno)["animales"]["total"], 2)

    def test_inicio_responde_para_cada_rol(self):
        for rol in (Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR, Rol.FINANCIERO, Rol.ADMINISTRADOR):
            m = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(m.usuario)
            self.assertEqual(self.client.get(url("empresas:inicio", self.empresa)).status_code, 200, rol)


class ReportesTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Reportes")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.hoy = timezone.localdate()
        self.v_norte = hacer_animal(self.empresa, self.norte, "N1", sexo="hembra")
        self.v_sur = hacer_animal(self.empresa, self.sur, "S1", sexo="hembra")
        ProduccionLeche.objects.create(empresa=self.empresa, animal=self.v_norte, fecha=self.hoy, jornada="manana", litros=Decimal("12"))
        ProduccionLeche.objects.create(empresa=self.empresa, animal=self.v_sur, fecha=self.hoy, jornada="manana", litros=Decimal("20"))
        self.rango = {"desde": self.hoy - timedelta(days=5), "hasta": self.hoy}

    def test_permisos_por_reporte(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.client.force_login(trabajador.usuario)
        self.assertEqual(self.client.get(url("panel:reportes", self.empresa)).status_code, 403)
        veterinario = agregar_miembro(self.empresa, Rol.VETERINARIO, fincas=[self.norte])
        self.client.force_login(veterinario.usuario)
        self.assertEqual(self.client.get(url("panel:reporte", self.empresa, reporte="sanidad")).status_code, 200)
        self.assertEqual(self.client.get(url("panel:reporte", self.empresa, reporte="finanzas")).status_code, 403)
        self.assertEqual(self.client.get(url("panel:reporte", self.empresa, reporte="no-existe")).status_code, 404)

    def test_alcance_por_finca_y_filtro(self):
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.client.force_login(mayordomo.usuario)
        respuesta = self.client.get(url("panel:reporte", self.empresa, reporte="produccion"), self.rango)
        self.assertContains(respuesta, "N1")
        self.assertNotContains(respuesta, "S1")
        # Una finca fuera de su alcance no es una opción válida: el formulario falla y no hay datos.
        respuesta = self.client.get(url("panel:reporte", self.empresa, reporte="produccion"), {**self.rango, "finca": self.sur.pk})
        self.assertNotContains(respuesta, "S1")

    def test_csv_y_neutralizacion(self):
        Transaccion.objects.create(
            empresa=self.empresa, tipo="gasto", categoria="otros_gastos", descripcion="x", monto=Decimal("50"), fecha=self.hoy
        )
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.get(url("panel:reporte", self.empresa, reporte="produccion"), {**self.rango, "formato": "csv"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("text/csv", respuesta["Content-Type"])
        cuerpo = respuesta.content.decode("utf-8-sig")
        self.assertIn("N1", cuerpo)
        self.assertIn("S1", cuerpo)
        from apps.auditoria.models import RegistroAuditoria
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=self.empresa, accion="reportes.exportado").exists())

    def test_formula_en_nombre_se_neutraliza(self):
        hacer_animal(self.empresa, self.norte, "F1", nombre="=CMD()", sexo="hembra")
        animal = self.empresa.animales.get(numero_arete="F1") if hasattr(self.empresa, "animales") else None
        if animal is None:
            from apps.ganaderia.models import Animal
            animal = Animal.objects.get(numero_arete="F1")
        ProduccionLeche.objects.create(empresa=self.empresa, animal=animal, fecha=self.hoy, jornada="manana", litros=Decimal("5"))
        self.client.force_login(self.propietario.usuario)
        cuerpo = self.client.get(url("panel:reporte", self.empresa, reporte="produccion"), {**self.rango, "formato": "csv"}).content.decode("utf-8-sig")
        self.assertNotIn(",=CMD()", cuerpo)

    def test_otra_empresa_no_entra(self):
        otra, propietario_ajeno = hacer_empresa("Ajena")
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.get(url("panel:reporte", self.empresa, reporte="produccion")).status_code, 404)

    def test_todos_los_reportes_cargan_para_el_propietario(self):
        self.client.force_login(self.propietario.usuario)
        for slug in ("animales", "produccion", "sanidad", "pesajes", "finanzas"):
            r = self.client.get(url("panel:reporte", self.empresa, reporte=slug), self.rango if slug != "animales" else {**self.rango})
            self.assertEqual(r.status_code, 200, slug)
