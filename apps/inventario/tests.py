from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_empresa, hacer_finca

from . import servicios
from .models import MovimientoInventario, Producto


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


def hacer_producto(empresa, finca, nombre="Sal mineralizada", **extra):
    extra.setdefault("categoria", "alimento")
    return Producto.objects.create(empresa=empresa, finca=finca, nombre=nombre, **extra)


class InventarioTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Inventario")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.hoy = timezone.localdate()
        self.producto = hacer_producto(self.empresa, self.norte)

    def mover(self, membresia, tipo, cantidad, producto=None, **extra):
        return servicios.registrar_movimiento(
            producto=producto or self.producto, membresia=membresia, tipo=tipo, cantidad=cantidad, fecha=self.hoy, **extra
        )

    def test_entrada_salida_y_ajuste_actualizan_la_existencia(self):
        self.mover(self.propietario, "entrada", "100", costo_unitario=Decimal("2500"))
        self.mover(self.propietario, "salida", "30")
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.cantidad_actual, Decimal("70.00"))
        movimiento = self.mover(self.propietario, "ajuste", "65")
        self.producto.refresh_from_db()
        self.assertEqual((self.producto.cantidad_actual, movimiento.saldo), (Decimal("65.00"), Decimal("65.00")))
        self.assertEqual(self.producto.movimientos.count(), 3)

    def test_no_se_puede_sacar_mas_de_lo_que_hay(self):
        self.mover(self.propietario, "entrada", "10")
        with self.assertRaises(ValidationError):
            self.mover(self.propietario, "salida", "10.01")
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.cantidad_actual, Decimal("10.00"))

    def test_cantidades_y_fechas_invalidas(self):
        for tipo, cantidad in (("entrada", "0"), ("salida", "-1"), ("ajuste", "-3")):
            with self.subTest(tipo=tipo), self.assertRaises(ValidationError):
                self.mover(self.propietario, tipo, cantidad)
        with self.assertRaises(ValidationError):
            servicios.registrar_movimiento(
                producto=self.producto, membresia=self.propietario, tipo="entrada", cantidad="1",
                fecha=self.hoy.replace(year=self.hoy.year + 1),
            )

    def test_el_costo_solo_se_guarda_en_entradas(self):
        self.mover(self.propietario, "entrada", "5", costo_unitario=Decimal("10"))
        salida = self.mover(self.propietario, "salida", "1", costo_unitario=Decimal("10"))
        self.assertIsNone(salida.costo_unitario)

    def test_los_movimientos_no_se_editan(self):
        movimiento = self.mover(self.propietario, "entrada", "5")
        movimiento.detalle = "cambiado"
        with self.assertRaises(ValidationError):
            movimiento.save()

    def test_la_existencia_nunca_queda_negativa_en_la_base(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Producto.objects.filter(pk=self.producto.pk).update(cantidad_actual=Decimal("-1"))

    def test_producto_inactivo_no_se_mueve(self):
        self.producto.activo = False
        self.producto.save()
        with self.assertRaises(ValidationError):
            self.mover(self.propietario, "entrada", "1")

    def test_permiso_y_alcance_en_el_servicio(self):
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        with self.assertRaises(PermissionDenied):
            self.mover(financiero, "entrada", "1")  # puede ver, no administrar
        mayordomo_sur = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.sur])
        with self.assertRaises(PermissionDenied):
            self.mover(mayordomo_sur, "entrada", "1")  # el producto está en otra finca
        otra, propietario_ajeno = hacer_empresa("Otra")
        with self.assertRaises(PermissionDenied):
            self.mover(propietario_ajeno, "entrada", "1")
        self.assertFalse(MovimientoInventario.objects.exists())

    def test_el_modelo_rechaza_finca_de_otra_empresa(self):
        otra, _ = hacer_empresa("Otra 2")
        with self.assertRaises(ValidationError):
            Producto.objects.create(empresa=self.empresa, finca=hacer_finca(otra), nombre="X")

    def test_bajo_minimo(self):
        producto = hacer_producto(self.empresa, self.norte, "Melaza", stock_minimo=Decimal("20"))
        self.assertTrue(producto.bajo_minimo)  # existencia 0 <= 20
        self.mover(self.propietario, "entrada", "21", producto=producto)
        producto.refresh_from_db()
        self.assertFalse(producto.bajo_minimo)
        self.assertFalse(self.producto.bajo_minimo)  # sin mínimo configurado


class VistasDeInventarioTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Vistas inv")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.hoy = timezone.localdate()

    def test_crear_producto_con_existencia_inicial(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("inventario:crear", self.empresa), {
            "finca": self.norte.pk, "nombre": "Concentrado", "categoria": "alimento", "unidad": "bulto",
            "stock_minimo": "5", "activo": "on", "existencia_inicial": "40",
        })
        producto = Producto.objects.get()
        self.assertRedirects(respuesta, url("inventario:detalle", self.empresa, pk=producto.pk))
        self.assertEqual((producto.empresa, producto.cantidad_actual), (self.empresa, Decimal("40.00")))
        self.assertEqual(producto.movimientos.get().detalle, "Existencia inicial")

    def test_nombre_repetido_en_la_finca(self):
        hacer_producto(self.empresa, self.norte, "Sal")
        self.client.force_login(self.propietario.usuario)
        datos = {"finca": self.norte.pk, "nombre": "sal", "categoria": "alimento", "unidad": "kg", "stock_minimo": "0", "activo": "on"}
        self.assertEqual(self.client.post(url("inventario:crear", self.empresa), datos).status_code, 200)
        self.assertEqual(self.client.post(url("inventario:crear", self.empresa), {**datos, "finca": self.sur.pk}).status_code, 302)

    def test_la_existencia_no_se_edita_por_post(self):
        producto = hacer_producto(self.empresa, self.norte)
        self.client.force_login(self.propietario.usuario)
        self.client.post(url("inventario:editar", self.empresa, pk=producto.pk), {
            "finca": self.sur.pk, "nombre": "Sal nueva", "categoria": "alimento", "unidad": "kg",
            "stock_minimo": "0", "activo": "on", "cantidad_actual": "9999",
        })
        producto.refresh_from_db()
        self.assertEqual((producto.nombre, producto.finca, producto.cantidad_actual), ("Sal nueva", self.norte, 0))

    def test_roles(self):
        producto = hacer_producto(self.empresa, self.norte)
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.client.force_login(financiero.usuario)
        self.assertEqual(self.client.get(url("inventario:lista", self.empresa)).status_code, 200)
        self.assertEqual(self.client.get(url("inventario:crear", self.empresa)).status_code, 403)
        self.assertEqual(self.client.get(url("inventario:movimiento", self.empresa, pk=producto.pk)).status_code, 403)
        veterinario = agregar_miembro(self.empresa, Rol.VETERINARIO, fincas=[self.norte])
        self.client.force_login(veterinario.usuario)
        self.assertEqual(self.client.get(url("inventario:lista", self.empresa)).status_code, 403)

    def test_alcance_por_finca_y_empresa(self):
        hacer_producto(self.empresa, self.norte, "Producto del norte")
        del_sur = hacer_producto(self.empresa, self.sur, "Producto del sur")
        otra, propietario_ajeno = hacer_empresa("Otra 3")
        hacer_producto(otra, hacer_finca(otra), "Producto ajeno")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.client.force_login(mayordomo.usuario)
        pagina = self.client.get(url("inventario:lista", self.empresa))
        self.assertContains(pagina, "Producto del norte")
        self.assertNotContains(pagina, "Producto del sur")
        self.assertNotContains(pagina, "Producto ajeno")
        self.assertEqual(self.client.get(url("inventario:detalle", self.empresa, pk=del_sur.pk)).status_code, 404)
        # crear producto en finca ajena
        datos = {"finca": self.sur.pk, "nombre": "X", "categoria": "otro", "unidad": "unidad", "stock_minimo": "0", "activo": "on"}
        self.assertEqual(self.client.post(url("inventario:crear", self.empresa), datos).status_code, 200)

    def test_registrar_movimiento_por_la_vista_y_errores_en_el_formulario(self):
        producto = hacer_producto(self.empresa, self.norte)
        self.client.force_login(self.propietario.usuario)
        ruta = url("inventario:movimiento", self.empresa, pk=producto.pk)
        base = {"fecha": self.hoy.isoformat()}
        self.assertEqual(self.client.post(ruta, {**base, "tipo": "salida", "cantidad": "5"}).status_code, 200)  # sin existencia
        self.assertEqual(self.client.post(ruta, {**base, "tipo": "entrada", "cantidad": "0"}).status_code, 200)
        self.assertEqual(self.client.post(ruta, {**base, "tipo": "entrada", "cantidad": "12.5", "costo_unitario": "100"}).status_code, 302)
        producto.refresh_from_db()
        self.assertEqual(producto.cantidad_actual, Decimal("12.50"))

    def test_filtro_de_existencia_baja(self):
        hacer_producto(self.empresa, self.norte, "Producto bajo", stock_minimo=Decimal("10"))
        suficiente = hacer_producto(self.empresa, self.norte, "Producto suficiente", stock_minimo=Decimal("10"))
        Producto.objects.filter(pk=suficiente.pk).update(cantidad_actual=Decimal("50"))
        self.client.force_login(self.propietario.usuario)
        pagina = self.client.get(url("inventario:lista", self.empresa), {"bajo": "on"})
        self.assertContains(pagina, "Producto bajo")
        self.assertNotContains(pagina, "Producto suficiente")
