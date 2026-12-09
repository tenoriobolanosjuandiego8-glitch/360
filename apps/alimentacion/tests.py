from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.inventario import servicios as servicios_inventario
from apps.inventario.models import MovimientoInventario, Producto
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca, hacer_lote

from . import servicios
from .models import RegistroAlimentacion


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class AlimentacionTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Alimentación")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.lote = hacer_lote(self.empresa, self.norte, "Levante")
        for i in range(3):
            hacer_animal(self.empresa, self.norte, f"L-{i}", lote=self.lote)
        hacer_animal(self.empresa, self.norte, "SIN-LOTE")
        hacer_animal(self.empresa, self.norte, "VENDIDO", lote=self.lote, estado="vendido")
        self.hoy = timezone.localdate()
        self.heno = self.producto(self.norte, "Heno", cantidad="100")

    def producto(self, finca, nombre, cantidad="0", categoria="alimento"):
        p = Producto.objects.create(empresa=self.empresa, finca=finca, nombre=nombre, categoria=categoria)
        if Decimal(cantidad) > 0:
            servicios_inventario.aplicar_movimiento(
                producto=p, membresia=self.propietario, tipo="entrada", cantidad=cantidad, fecha=self.hoy
            )
        p.refresh_from_db()
        return p

    def registrar(self, usuario, **extra):
        datos = {
            "finca": self.norte.pk, "lote": self.lote.pk, "producto": self.heno.pk,
            "fecha": self.hoy.isoformat(), "cantidad": "20",
        }
        datos.update(extra)
        self.client.force_login(usuario)
        return self.client.post(url("alimentacion:crear", self.empresa), datos)

    def test_registrar_descuenta_del_inventario_y_cuenta_animales(self):
        self.assertRedirects(self.registrar(self.propietario.usuario), url("alimentacion:lista", self.empresa))
        registro = RegistroAlimentacion.objects.get()
        self.heno.refresh_from_db()
        self.assertEqual(self.heno.cantidad_actual, Decimal("80.00"))
        self.assertEqual(registro.animales_atendidos, 3)  # solo activos del lote
        self.assertEqual(registro.movimiento.tipo, "salida")
        self.assertEqual(registro.registrado_por, self.propietario.usuario)

    def test_toda_la_finca_cuenta_los_activos_de_la_finca(self):
        self.registrar(self.propietario.usuario, lote="")
        self.assertEqual(RegistroAlimentacion.objects.get().animales_atendidos, 4)

    def test_sin_existencia_suficiente_no_guarda_nada(self):
        respuesta = self.registrar(self.propietario.usuario, cantidad="100.01")
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "No hay suficiente existencia")
        self.assertFalse(RegistroAlimentacion.objects.exists())
        self.heno.refresh_from_db()
        self.assertEqual(self.heno.cantidad_actual, Decimal("100.00"))
        self.assertEqual(MovimientoInventario.objects.filter(tipo="salida").count(), 0)

    def test_referencias_inconsistentes(self):
        otro_lote = hacer_lote(self.empresa, self.sur, "Otro")
        medicina = self.producto(self.norte, "Vitamina", "5", categoria="medicamento")
        del_sur = self.producto(self.sur, "Heno sur", "50")
        otra, _ = hacer_empresa("Otra")
        ajeno = Producto.objects.create(empresa=otra, finca=hacer_finca(otra), nombre="Heno ajeno", categoria="alimento")
        for nombre, extra in {
            "lote de otra finca": {"lote": otro_lote.pk},
            "producto que no es alimento": {"producto": medicina.pk},
            "producto de otra finca": {"producto": del_sur.pk},
            "producto de otra empresa": {"producto": ajeno.pk},
            "cantidad cero": {"cantidad": "0"},
        }.items():
            with self.subTest(nombre):
                self.assertEqual(self.registrar(self.propietario.usuario, **extra).status_code, 200)
        self.assertFalse(RegistroAlimentacion.objects.exists())

    def test_roles_y_alcance(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.assertEqual(self.registrar(trabajador.usuario).status_code, 302)  # alimentar es trabajo de campo
        veterinario = agregar_miembro(self.empresa, Rol.VETERINARIO, fincas=[self.norte])
        self.client.force_login(veterinario.usuario)
        self.assertEqual(self.client.get(url("alimentacion:lista", self.empresa)).status_code, 200)
        self.assertEqual(self.registrar(veterinario.usuario).status_code, 403)
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.client.force_login(financiero.usuario)
        self.assertEqual(self.client.get(url("alimentacion:lista", self.empresa)).status_code, 403)
        sur = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.sur])
        self.assertEqual(self.registrar(sur.usuario).status_code, 200)  # finca y producto fuera de su alcance
        self.assertEqual(RegistroAlimentacion.objects.count(), 1)

    def test_el_servicio_tambien_comprueba_el_alcance(self):
        mayordomo_sur = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.sur])
        self.registrar(self.propietario.usuario)
        registro = RegistroAlimentacion.objects.get()
        with self.assertRaises(PermissionDenied):
            servicios.anular_alimentacion(registro=registro, membresia=mayordomo_sur)

    def test_anular_devuelve_la_cantidad_una_sola_vez(self):
        self.registrar(self.propietario.usuario)
        registro = RegistroAlimentacion.objects.get()
        self.client.force_login(self.propietario.usuario)
        ruta = url("alimentacion:anular", self.empresa, pk=registro.pk)
        self.assertEqual(self.client.get(ruta).status_code, 405)  # solo POST
        self.assertEqual(self.client.post(ruta).status_code, 302)
        self.heno.refresh_from_db()
        self.assertEqual(self.heno.cantidad_actual, Decimal("100.00"))
        registro.refresh_from_db()
        self.assertTrue(registro.anulado)
        self.client.post(ruta)  # segunda vez: no vuelve a sumar
        self.heno.refresh_from_db()
        self.assertEqual(self.heno.cantidad_actual, Decimal("100.00"))
        with self.assertRaises(ValidationError):
            servicios.anular_alimentacion(registro=registro, membresia=self.propietario)

    def test_no_se_anula_un_registro_de_otra_empresa(self):
        self.registrar(self.propietario.usuario)
        registro = RegistroAlimentacion.objects.get()
        otra, propietario_ajeno = hacer_empresa("Otra 2")
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.post(url("alimentacion:anular", otra, pk=registro.pk)).status_code, 404)
        self.assertEqual(self.client.post(url("alimentacion:anular", self.empresa, pk=registro.pk)).status_code, 404)
        registro.refresh_from_db()
        self.assertFalse(registro.anulado)

    def test_la_lista_respeta_el_alcance(self):
        self.registrar(self.propietario.usuario)
        sur = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.sur])
        self.client.force_login(sur.usuario)
        self.assertNotContains(self.client.get(url("alimentacion:lista", self.empresa)), "Heno")
        self.client.force_login(self.propietario.usuario)
        self.assertContains(self.client.get(url("alimentacion:lista", self.empresa)), "Heno")
