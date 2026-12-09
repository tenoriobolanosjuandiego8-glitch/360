from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria
from apps.empresas.roles import Rol
from apps.inventario import servicios as servicios_inventario
from apps.inventario.models import Producto
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca

from . import servicios
from .models import Transaccion


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class FinanzasTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Finanzas")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.hoy = timezone.localdate()
        self.financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)

    def datos(self, **extra):
        datos = {
            "tipo": "gasto", "categoria": "alimentacion", "fecha": self.hoy.isoformat(), "monto": "150000",
            "descripcion": "Concentrado", "tercero": "Agro S.A.S.",
        }
        datos.update(extra)
        return datos

    def crear(self, usuario, **extra):
        self.client.force_login(usuario)
        return self.client.post(url("finanzas:crear", self.empresa), self.datos(**extra))

    def hacer(self, **extra):
        valores = dict(tipo="gasto", categoria="alimentacion", fecha=self.hoy, monto=Decimal("1000"), descripcion="x")
        valores.update(extra)
        return Transaccion.objects.create(empresa=self.empresa, **valores)

    def test_financiero_y_propietario_registran(self):
        for usuario in (self.financiero.usuario, self.propietario.usuario):
            self.assertRedirects(self.crear(usuario), url("finanzas:lista", self.empresa))
        t = Transaccion.objects.first()
        self.assertEqual((t.empresa, t.monto), (self.empresa, Decimal("150000.00")))
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=self.empresa, accion="finanzas.creada").exists())

    def test_roles_sin_acceso(self):
        for rol in (Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            self.assertEqual(self.client.get(url("finanzas:lista", self.empresa)).status_code, 403)
            self.assertEqual(self.client.get(url("finanzas:resumen", self.empresa)).status_code, 403)
            self.assertEqual(self.client.get(url("finanzas:exportar", self.empresa)).status_code, 403)
            self.assertEqual(self.crear(miembro.usuario).status_code, 403)
        self.assertFalse(Transaccion.objects.exists())

    def test_sin_sesion_redirige(self):
        self.assertEqual(self.client.get(url("finanzas:lista", self.empresa)).status_code, 302)

    def test_validaciones(self):
        casos = {
            "categoría de ingreso en un gasto": {"categoria": "venta_leche"},
            "categoría de gasto en un ingreso": {"tipo": "ingreso"},
            "monto cero": {"monto": "0"}, "monto negativo": {"monto": "-5"}, "monto texto": {"monto": "mucho"},
            "fecha futura": {"fecha": (self.hoy + timedelta(days=1)).isoformat()},
            "sin descripción": {"descripcion": ""},
        }
        for nombre, extra in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.crear(self.propietario.usuario, **extra).status_code, 200)
        self.assertFalse(Transaccion.objects.exists())

    def test_el_modelo_tambien_exige_categoria_coherente(self):
        with self.assertRaises(ValidationError):
            self.hacer(tipo="ingreso", categoria="alimentacion")

    def test_referencias_de_otra_empresa(self):
        otra, _ = hacer_empresa("Otra")
        finca_ajena = hacer_finca(otra)
        animal_ajeno = hacer_animal(otra, finca_ajena, "AJ-1")
        self.assertEqual(self.crear(self.propietario.usuario, finca=finca_ajena.pk).status_code, 200)
        self.assertEqual(self.crear(self.propietario.usuario, animal=animal_ajeno.pk).status_code, 200)
        with self.assertRaises(ValidationError):
            self.hacer(finca=finca_ajena)
        self.assertFalse(Transaccion.objects.exists())

    def test_la_empresa_no_se_inyecta(self):
        otra, _ = hacer_empresa("Otra 2")
        self.crear(self.propietario.usuario, empresa=otra.pk)
        self.assertEqual(Transaccion.objects.get().empresa, self.empresa)

    def test_editar_y_aislamiento(self):
        t = self.hacer(descripcion="original")
        self.client.force_login(self.financiero.usuario)
        self.client.post(url("finanzas:editar", self.empresa, pk=t.pk), self.datos(descripcion="corregida"))
        t.refresh_from_db()
        self.assertEqual(t.descripcion, "corregida")
        otra, propietario_ajeno = hacer_empresa("Otra 3")
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.get(url("finanzas:editar", otra, pk=t.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("finanzas:editar", self.empresa, pk=t.pk)).status_code, 404)

    def test_lista_filtros_y_totales(self):
        self.hacer(descripcion="Venta de leche junio", tipo="ingreso", categoria="venta_leche", monto=Decimal("500000"))
        self.hacer(descripcion="Compra de sal", monto=Decimal("120000"))
        otra, _ = hacer_empresa("Otra 4")
        Transaccion.objects.create(empresa=otra, tipo="gasto", categoria="otros_gastos", fecha=self.hoy, monto=999, descripcion="ajeno")
        self.client.force_login(self.propietario.usuario)
        pagina = self.client.get(url("finanzas:lista", self.empresa))
        self.assertNotContains(pagina, "ajeno")
        self.assertEqual((pagina.context["ingresos"], pagina.context["gastos"], pagina.context["balance"]), (Decimal("500000"), Decimal("120000"), Decimal("380000")))
        solo_gastos = self.client.get(url("finanzas:lista", self.empresa), {"tipo": "gasto"})
        self.assertContains(solo_gastos, "Compra de sal")
        self.assertNotContains(solo_gastos, "Venta de leche junio")
        self.assertEqual(solo_gastos.context["ingresos"], 0)

    def test_resumen_mensual(self):
        primero = self.hoy.replace(day=1)
        anterior = primero - timedelta(days=1)
        self.hacer(tipo="ingreso", categoria="venta_animales", monto=Decimal("1000000"), fecha=primero)
        self.hacer(categoria="sanidad", monto=Decimal("250000"), fecha=primero)
        self.hacer(categoria="alimentacion", monto=Decimal("750000"), fecha=primero)
        self.hacer(categoria="alimentacion", monto=Decimal("40000"), fecha=anterior)
        resumen = servicios.resumen_financiero(self.financiero, self.hoy.year, self.hoy.month)
        self.assertEqual((resumen["ingresos"], resumen["gastos"], resumen["balance"]), (Decimal("1000000"), Decimal("1000000"), Decimal("0")))
        self.assertEqual(resumen["por_categoria"]["gasto"][0]["categoria"], "Alimentación")
        self.assertEqual(resumen["por_categoria"]["gasto"][0]["porcentaje"], 75)
        self.assertEqual(len(resumen["serie"]), 6)
        self.assertEqual(resumen["serie"][-2]["gastos"], Decimal("40000"))

    def test_resumen_en_enero_retrocede_al_anio_anterior(self):
        resumen = servicios.resumen_financiero(self.propietario, 2026, 1)
        self.assertEqual([(f["anio"], f["mes"]) for f in resumen["serie"]], [(2025, 8), (2025, 9), (2025, 10), (2025, 11), (2025, 12), (2026, 1)])

    def test_vista_del_resumen_ignora_meses_invalidos_o_futuros(self):
        self.client.force_login(self.propietario.usuario)
        for mes in ("abc", "2999-01", "2026-13", "2026"):
            self.assertEqual(self.client.get(url("finanzas:resumen", self.empresa), {"mes": mes}).status_code, 200)

    def test_resumen_suma_compras_de_inventario(self):
        producto = Producto.objects.create(empresa=self.empresa, finca=self.norte, nombre="Sal", categoria="alimento")
        servicios_inventario.aplicar_movimiento(
            producto=producto, membresia=self.propietario, tipo="entrada", cantidad="10", fecha=self.hoy, costo_unitario=Decimal("2000")
        )
        resumen = servicios.resumen_financiero(self.propietario, self.hoy.year, self.hoy.month)
        self.assertEqual(resumen["compras_de_inventario"], Decimal("20000"))

    def test_exportar_csv(self):
        self.hacer(descripcion="=HYPERLINK(\"http://x\")", tercero="+cmd")
        otra, _ = hacer_empresa("Otra 5")
        Transaccion.objects.create(empresa=otra, tipo="gasto", categoria="otros_gastos", fecha=self.hoy, monto=5, descripcion="ajeno-csv")
        self.client.force_login(self.financiero.usuario)
        respuesta = self.client.get(url("finanzas:exportar", self.empresa))
        contenido = respuesta.content.decode("utf-8-sig")
        self.assertIn("text/csv", respuesta["Content-Type"])
        self.assertIn("'=HYPERLINK", contenido)
        self.assertIn("'+cmd", contenido)
        self.assertNotIn("ajeno-csv", contenido)
        self.assertTrue(RegistroAuditoria.objects.filter(accion="finanzas.exportada").exists())
