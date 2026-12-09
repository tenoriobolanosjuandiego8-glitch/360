from datetime import timedelta
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.inventario.models import Producto
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca
from apps.tareas.models import Tarea

from . import servicios
from .models import Alerta


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class AlertasTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Alertas")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.hoy = timezone.localdate()

    def tarea_vencida(self, finca, titulo="Vencida"):
        return Tarea.objects.create(empresa=self.empresa, titulo=titulo, finca=finca, fecha_limite=self.hoy - timedelta(days=2))

    def test_genera_sin_duplicar(self):
        self.tarea_vencida(self.norte)
        primera = servicios.generar_alertas(self.empresa)
        segunda = servicios.generar_alertas(self.empresa)
        self.assertEqual(primera["creadas"], 1)
        self.assertEqual(segunda["creadas"], 0)
        self.assertEqual(Alerta.objects.filter(empresa=self.empresa).count(), 1)

    def test_se_resuelve_cuando_desaparece_la_causa(self):
        tarea = self.tarea_vencida(self.norte)
        servicios.generar_alertas(self.empresa)
        Tarea.objects.filter(pk=tarea.pk).update(estado=Tarea.Estado.COMPLETADA)
        servicios.generar_alertas(self.empresa)
        self.assertEqual(Alerta.objects.get(empresa=self.empresa).estado, Alerta.Estado.RESUELTA)

    def test_descartada_no_reaparece(self):
        self.tarea_vencida(self.norte)
        servicios.generar_alertas(self.empresa)
        Alerta.objects.update(estado=Alerta.Estado.DESCARTADA)
        servicios.generar_alertas(self.empresa)
        self.assertEqual(Alerta.objects.get().estado, Alerta.Estado.DESCARTADA)

    def test_stock_bajo(self):
        Producto.objects.create(empresa=self.empresa, finca=self.norte, nombre="Sal", stock_minimo=Decimal("10"), cantidad_actual=Decimal("2"))
        servicios.generar_alertas(self.empresa)
        self.assertTrue(Alerta.objects.filter(empresa=self.empresa, tipo=Alerta.Tipo.STOCK_BAJO).exists())

    def test_visibilidad_por_permiso_y_finca(self):
        self.tarea_vencida(self.norte, "Norte")
        self.tarea_vencida(self.sur, "Sur")
        Producto.objects.create(empresa=self.empresa, finca=self.norte, nombre="Sal", stock_minimo=Decimal("10"), cantidad_actual=Decimal("2"))
        servicios.generar_alertas(self.empresa)
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.assertEqual(
            sorted(Alerta.objects.para_membresia(mayordomo).values_list("titulo", flat=True)).count("Sur"), 0
        )
        titulos_mayordomo = " ".join(Alerta.objects.para_membresia(mayordomo).values_list("titulo", flat=True))
        self.assertIn("Norte", titulos_mayordomo)
        self.assertNotIn("Sur", titulos_mayordomo)
        # El financiero no tiene tareas.ver, pero sí inventario.ver.
        tipos = set(Alerta.objects.para_membresia(financiero).values_list("tipo", flat=True))
        self.assertEqual(tipos, {Alerta.Tipo.STOCK_BAJO})

    def test_otra_empresa_no_se_ve_ni_se_descarta(self):
        otra, propietario_ajeno = hacer_empresa("Ajena")
        finca_ajena = hacer_finca(otra, "Ajena")
        Tarea.objects.create(empresa=otra, titulo="Ajena", finca=finca_ajena, fecha_limite=self.hoy - timedelta(days=1))
        servicios.generar_alertas(otra)
        ajena = Alerta.objects.get(empresa=otra)
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.get(url("alertas:lista", self.empresa))
        self.assertNotContains(respuesta, "Ajena")
        respuesta = self.client.post(url("alertas:descartar", self.empresa, pk=ajena.pk))
        self.assertEqual(respuesta.status_code, 404)
        ajena.refresh_from_db()
        self.assertEqual(ajena.estado, Alerta.Estado.ACTIVA)

    def test_descartar_y_actualizar(self):
        self.tarea_vencida(self.norte)
        servicios.generar_alertas(self.empresa)
        alerta = Alerta.objects.get()
        self.client.force_login(self.propietario.usuario)
        self.client.post(url("alertas:descartar", self.empresa, pk=alerta.pk))
        alerta.refresh_from_db()
        self.assertEqual(alerta.estado, Alerta.Estado.DESCARTADA)
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.client.force_login(trabajador.usuario)
        self.assertEqual(self.client.post(url("alertas:actualizar", self.empresa)).status_code, 403)

    def test_comando(self):
        self.tarea_vencida(self.norte)
        salida = StringIO()
        call_command("generar_alertas", empresa=self.empresa.slug, stdout=salida)
        self.assertEqual(Alerta.objects.filter(empresa=self.empresa).count(), 1)
        self.assertIn("Listo", salida.getvalue())
