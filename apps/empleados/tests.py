from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_empresa, hacer_finca

from .models import Empleado


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class EmpleadosTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Empleados")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.hoy = timezone.localdate()

    def hacer(self, **extra):
        valores = dict(nombres="Luis", apellidos="Pérez", cargo="Vaquero", fecha_ingreso=self.hoy - timedelta(days=100))
        valores.update(extra)
        return Empleado.objects.create(empresa=self.empresa, **valores)

    def datos(self, **extra):
        datos = {
            "nombres": "Ana", "apellidos": "Rojas", "documento": "1.020 304", "cargo": "Ordeñadora",
            "finca": self.norte.pk, "telefono": "3001234567", "fecha_ingreso": (self.hoy - timedelta(days=30)).isoformat(),
            "estado": "activo", "salario_mensual": "1500000",
        }
        datos.update(extra)
        return datos

    def crear(self, usuario, **extra):
        self.client.force_login(usuario)
        return self.client.post(url("empleados:crear", self.empresa), self.datos(**extra))

    def test_propietario_crea_y_se_normaliza_la_cedula(self):
        self.assertEqual(self.crear(self.propietario.usuario).status_code, 302)
        e = Empleado.objects.get()
        self.assertEqual((e.empresa, e.documento, e.salario_mensual), (self.empresa, "1.020304", Decimal("1500000.00")))

    def test_quien_solo_ve_no_crea_ni_edita(self):
        empleado = self.hacer(finca=self.norte)
        for rol in (Rol.MAYORDOMO, Rol.FINANCIERO):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            self.assertEqual(self.client.get(url("empleados:lista", self.empresa)).status_code, 200)
            self.assertEqual(self.crear(miembro.usuario).status_code, 403)
            self.assertEqual(self.client.get(url("empleados:editar", self.empresa, pk=empleado.pk)).status_code, 403)

    def test_roles_sin_acceso(self):
        for rol in (Rol.VETERINARIO, Rol.TRABAJADOR):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            self.assertEqual(self.client.get(url("empleados:lista", self.empresa)).status_code, 403)

    def test_cedula_unica_por_empresa(self):
        self.crear(self.propietario.usuario)
        self.assertEqual(self.crear(self.propietario.usuario, documento="1020304").status_code, 200)
        otra, propietario_ajeno = hacer_empresa("Otra")
        Empleado.objects.create(empresa=otra, nombres="X", apellidos="Y", cargo="Z", documento="1.020304", fecha_ingreso=self.hoy)
        self.assertEqual(Empleado.objects.count(), 2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Empleado.objects.create(empresa=self.empresa, nombres="A", apellidos="B", cargo="C", documento="1.020304", fecha_ingreso=self.hoy)
        # sin cédula se pueden repetir
        self.hacer(documento=""); self.hacer(documento="", nombres="Otro")

    def test_datos_sensibles_segun_el_rol(self):
        empleado = self.hacer(finca=self.norte, documento="7788991", salario_mensual=Decimal("2300000"))
        casos = {
            Rol.MAYORDOMO: (False, False), Rol.FINANCIERO: (False, True), Rol.ADMINISTRADOR: (True, True),
        }
        for rol, (ve_cedula, ve_salario) in casos.items():
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            pagina = self.client.get(url("empleados:detalle", self.empresa, pk=empleado.pk))
            texto = pagina.content.decode()
            self.assertEqual("7788991" in texto, ve_cedula, rol)
            self.assertEqual(any(f in texto for f in ("2.300.000", "2,300,000", "2300000")), ve_salario, rol)

    def test_el_salario_no_se_edita_sin_permiso_de_finanzas(self):
        from apps.empleados.forms import FormularioEmpleado
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.assertNotIn("salario_mensual", FormularioEmpleado(membresia=mayordomo).fields)
        self.assertIn("salario_mensual", FormularioEmpleado(membresia=self.propietario).fields)

    def test_mayordomo_solo_ve_empleados_de_sus_fincas(self):
        self.hacer(finca=self.norte, nombres="Del Norte")
        del_sur = self.hacer(finca=self.sur, nombres="Del Sur")
        self.hacer(finca=None, nombres="Sin Finca")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.client.force_login(mayordomo.usuario)
        pagina = self.client.get(url("empleados:lista", self.empresa))
        self.assertContains(pagina, "Del Norte")
        self.assertNotContains(pagina, "Del Sur")
        self.assertNotContains(pagina, "Sin Finca")
        self.assertEqual(self.client.get(url("empleados:detalle", self.empresa, pk=del_sur.pk)).status_code, 404)

    def test_aislamiento_entre_empresas(self):
        empleado = self.hacer(finca=self.norte)
        otra, propietario_ajeno = hacer_empresa("Otra 2")
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.get(url("empleados:detalle", otra, pk=empleado.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("empleados:detalle", self.empresa, pk=empleado.pk)).status_code, 404)
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.crear(self.propietario.usuario, finca=hacer_finca(otra).pk).status_code, 200)
        with self.assertRaises(ValidationError):
            self.hacer(finca=hacer_finca(otra))

    def test_retiro(self):
        self.assertEqual(self.crear(self.propietario.usuario, estado="retirado").status_code, 200)  # falta la fecha
        antes = (self.hoy - timedelta(days=60)).isoformat()
        self.assertEqual(self.crear(self.propietario.usuario, estado="retirado", fecha_retiro=antes).status_code, 200)  # antes de ingresar
        self.assertEqual(self.crear(self.propietario.usuario, estado="retirado", fecha_retiro=self.hoy.isoformat()).status_code, 302)
        activo = self.crear(self.propietario.usuario, documento="9", fecha_retiro=self.hoy.isoformat())
        self.assertEqual(activo.status_code, 302)
        self.assertIsNone(Empleado.objects.get(documento="9").fecha_retiro)
        with self.assertRaises(ValidationError):
            self.hacer(estado="retirado")

    def test_filtros(self):
        self.hacer(nombres="Marta", cargo="Mayordoma")
        self.hacer(nombres="Pedro", cargo="Vaquero", estado="retirado", fecha_retiro=self.hoy)
        self.client.force_login(self.propietario.usuario)
        pagina = self.client.get(url("empleados:lista", self.empresa), {"estado": "activo"})
        self.assertContains(pagina, "Marta")
        self.assertNotContains(pagina, "Pedro")
        self.assertContains(self.client.get(url("empleados:lista", self.empresa), {"q": "vaquero"}), "Pedro")
