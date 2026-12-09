from django.test import TestCase
from django.urls import reverse

from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.servicios import registrar_accion
from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_empresa, hacer_usuario


class RegistroAuditoriaTests(TestCase):
    def test_registra_usuario_empresa_y_objeto(self):
        empresa, propietario = hacer_empresa("Auditoría")
        registro = registrar_accion(
            accion="prueba.accion", modulo="pruebas", usuario=propietario.usuario, empresa=empresa,
            instancia=propietario, resumen="Prueba", cambios={"a": 1},
        )
        self.assertEqual(registro.empresa, empresa)
        self.assertEqual(registro.usuario, propietario.usuario)
        self.assertEqual(registro.tipo_objeto, "Membresia")
        self.assertEqual(registro.id_objeto, str(propietario.pk))
        self.assertEqual(registro.cambios, {"a": 1})

    def test_los_registros_son_inmutables(self):
        registro = registrar_accion(accion="x", modulo="pruebas", usuario=hacer_usuario())
        registro.resumen = "cambiado"
        with self.assertRaises(PermissionError):
            registro.save()
        with self.assertRaises(PermissionError):
            registro.delete()
        self.assertEqual(RegistroAuditoria.objects.count(), 1)

    def test_crear_finca_queda_registrado(self):
        empresa, propietario = hacer_empresa("Auditoría 2")
        self.client.force_login(propietario.usuario)
        self.client.post(
            reverse("fincas:crear", kwargs={"slug_empresa": empresa.slug}),
            {"nombre": "Finca Auditada", "estado": "activa"},
        )
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=empresa, accion="finca.creada").exists())


class VistaActividadTests(TestCase):
    def test_solo_muestra_la_actividad_de_la_propia_empresa(self):
        empresa_a, propietario_a = hacer_empresa("Actividad A")
        empresa_b, propietario_b = hacer_empresa("Actividad B")
        registrar_accion(
            accion="solo.b", modulo="pruebas", usuario=propietario_b.usuario, empresa=empresa_b,
            resumen="Secreto de la empresa B",
        )
        self.client.force_login(propietario_a.usuario)
        respuesta = self.client.get(reverse("auditoria:actividad", kwargs={"slug_empresa": empresa_a.slug}))
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, "Secreto de la empresa B")
        self.assertContains(respuesta, "Empresa creada: Actividad A")

    def test_roles_operativos_no_ven_la_actividad(self):
        empresa, _ = hacer_empresa("Actividad C")
        miembro = agregar_miembro(empresa, Rol.MAYORDOMO)
        self.client.force_login(miembro.usuario)
        respuesta = self.client.get(reverse("auditoria:actividad", kwargs={"slug_empresa": empresa.slug}))
        self.assertEqual(respuesta.status_code, 403)
