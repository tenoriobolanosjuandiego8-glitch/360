from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.models import Membresia
from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_empresa, hacer_finca

from . import servicios
from .forms import FormularioTarea, personas_asignables
from .models import Tarea


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class TareasTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Tareas")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.norte])
        self.trabajador_sur = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.sur])
        self.hoy = timezone.localdate()

    def hacer(self, titulo="Arreglar cerca", **extra):
        return Tarea.objects.create(empresa=self.empresa, titulo=titulo, **extra)

    def cambiar(self, usuario, tarea, accion):
        self.client.force_login(usuario)
        return self.client.post(url("tareas:cambiar_estado", self.empresa, pk=tarea.pk, accion=accion))

    def test_visibilidad(self):
        self.hacer("Del norte", finca=self.norte)
        self.hacer("Del sur", finca=self.sur)
        self.hacer("Sin finca ni dueño")
        self.hacer("Asignada a mí en el sur", finca=self.sur, asignada_a=self.trabajador)
        self.client.force_login(self.trabajador.usuario)
        pagina = self.client.get(url("tareas:lista", self.empresa))
        self.assertContains(pagina, "Del norte")
        self.assertContains(pagina, "Asignada a mí en el sur")
        self.assertNotContains(pagina, "Del sur<")
        self.assertNotContains(pagina, "Sin finca ni dueño")
        self.client.force_login(self.propietario.usuario)
        self.assertContains(self.client.get(url("tareas:lista", self.empresa)), "Sin finca ni dueño")

    def test_otra_empresa_no_se_ve_ni_se_toca(self):
        tarea = self.hacer("Mía", finca=self.norte)
        otra, propietario_ajeno = hacer_empresa("Otra")
        Tarea.objects.create(empresa=otra, titulo="Ajena", asignada_a=None)
        self.client.force_login(propietario_ajeno.usuario)
        self.assertNotContains(self.client.get(url("tareas:lista", otra)), "Mía")
        self.assertEqual(self.client.post(url("tareas:cambiar_estado", otra, pk=tarea.pk, accion="completar")).status_code, 404)
        self.assertEqual(self.client.get(url("tareas:editar", otra, pk=tarea.pk)).status_code, 404)

    def test_crear_exige_permiso(self):
        datos = {"titulo": "Nueva", "finca": self.norte.pk, "prioridad": "media"}
        for usuario in (self.trabajador.usuario,):
            self.client.force_login(usuario)
            self.assertEqual(self.client.post(url("tareas:crear", self.empresa), datos).status_code, 403)
        self.client.force_login(self.mayordomo.usuario)
        self.assertEqual(self.client.post(url("tareas:crear", self.empresa), datos).status_code, 302)
        tarea = Tarea.objects.get()
        self.assertEqual((tarea.estado, tarea.empresa, tarea.creada_por), ("pendiente", self.empresa, self.mayordomo.usuario))

    def test_el_mayordomo_debe_elegir_una_finca_suya(self):
        self.client.force_login(self.mayordomo.usuario)
        ruta = url("tareas:crear", self.empresa)
        self.assertEqual(self.client.post(ruta, {"titulo": "X", "prioridad": "media"}).status_code, 200)  # sin finca
        self.assertEqual(self.client.post(ruta, {"titulo": "X", "prioridad": "media", "finca": self.sur.pk}).status_code, 200)
        self.assertFalse(Tarea.objects.exists())
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.client.post(ruta, {"titulo": "Para toda la empresa", "prioridad": "alta"}).status_code, 302)

    def test_solo_se_asigna_a_quien_tiene_acceso(self):
        self.client.force_login(self.mayordomo.usuario)
        ruta = url("tareas:crear", self.empresa)
        base = {"titulo": "X", "prioridad": "media", "finca": self.norte.pk}
        self.assertEqual(self.client.post(ruta, {**base, "asignada_a": self.trabajador_sur.pk}).status_code, 200)
        self.assertEqual(self.client.post(ruta, {**base, "asignada_a": self.propietario.pk}).status_code, 200)  # ni lo ve
        self.assertEqual(self.client.post(ruta, {**base, "asignada_a": self.trabajador.pk}).status_code, 302)
        otra, otro = hacer_empresa("Otra 2")
        self.assertEqual(self.client.post(ruta, {**base, "asignada_a": otro.pk}).status_code, 200)
        self.assertEqual(Tarea.objects.count(), 1)

    def test_personas_asignables_no_filtra_a_toda_la_empresa(self):
        nombres = set(personas_asignables(self.mayordomo).values_list("pk", flat=True))
        self.assertEqual(nombres, {self.mayordomo.pk, self.trabajador.pk})
        todos = set(personas_asignables(self.propietario).values_list("pk", flat=True))
        self.assertIn(self.trabajador_sur.pk, todos)
        solo_norte = set(personas_asignables(self.propietario, self.norte).values_list("pk", flat=True))
        self.assertNotIn(self.trabajador_sur.pk, solo_norte)
        self.assertIn(self.propietario.pk, solo_norte)

    def test_el_modelo_rechaza_asignar_a_otra_empresa_o_a_un_retirado(self):
        otra, otro = hacer_empresa("Otra 3")
        with self.assertRaises(ValidationError):
            self.hacer(asignada_a=otro)
        self.trabajador.estado = Membresia.Estado.RETIRADA
        self.trabajador.save()
        with self.assertRaises(ValidationError):
            self.hacer(asignada_a=self.trabajador)

    def test_completar_solo_la_propia_y_no_cancelar(self):
        suya = self.hacer("Suya", finca=self.norte, asignada_a=self.trabajador)
        ajena = self.hacer("De otro", finca=self.norte, asignada_a=self.mayordomo)
        self.assertEqual(self.cambiar(self.trabajador.usuario, ajena, "completar").status_code, 403)
        ajena.refresh_from_db()
        self.assertEqual(ajena.estado, "pendiente")
        self.cambiar(self.trabajador.usuario, suya, "iniciar")
        suya.refresh_from_db()
        self.assertEqual(suya.estado, "en_curso")
        self.cambiar(self.trabajador.usuario, suya, "cancelar")
        suya.refresh_from_db()
        self.assertEqual(suya.estado, "en_curso")
        self.cambiar(self.trabajador.usuario, suya, "completar")
        suya.refresh_from_db()
        self.assertEqual(suya.estado, "completada")
        self.assertIsNotNone(suya.completada_en)

    def test_el_servicio_levanta_permission_denied(self):
        ajena = self.hacer("De otro", finca=self.norte, asignada_a=self.mayordomo)
        with self.assertRaises(PermissionDenied):
            servicios.cambiar_estado(tarea=ajena, membresia=self.trabajador, nuevo_estado="completada")
        sur = self.hacer("Del sur", finca=self.sur)
        with self.assertRaises(PermissionDenied):  # fuera de su alcance
            servicios.cambiar_estado(tarea=sur, membresia=self.mayordomo, nuevo_estado="completada")

    def test_transiciones_y_reabrir(self):
        tarea = self.hacer(finca=self.norte)
        servicios.cambiar_estado(tarea=tarea, membresia=self.mayordomo, nuevo_estado="completada")
        with self.assertRaises(ValidationError):
            servicios.cambiar_estado(tarea=tarea, membresia=self.mayordomo, nuevo_estado="completada")
        with self.assertRaises(ValidationError):
            servicios.cambiar_estado(tarea=tarea, membresia=self.mayordomo, nuevo_estado="en_curso")
        servicios.cambiar_estado(tarea=tarea, membresia=self.mayordomo, nuevo_estado="pendiente")
        tarea.refresh_from_db()
        self.assertEqual((tarea.estado, tarea.completada_en), ("pendiente", None))
        with self.assertRaises(ValidationError):
            servicios.cambiar_estado(tarea=tarea, membresia=self.mayordomo, nuevo_estado="inventado")

    def test_cambiar_estado_solo_por_post(self):
        tarea = self.hacer(finca=self.norte)
        self.client.force_login(self.mayordomo.usuario)
        self.assertEqual(self.client.get(url("tareas:cambiar_estado", self.empresa, pk=tarea.pk, accion="completar")).status_code, 405)

    def test_editar_no_cambia_el_estado(self):
        tarea = self.hacer(finca=self.norte)
        self.client.force_login(self.mayordomo.usuario)
        self.client.post(url("tareas:editar", self.empresa, pk=tarea.pk), {
            "titulo": "Renombrada", "finca": self.norte.pk, "prioridad": "alta", "estado": "completada",
        })
        tarea.refresh_from_db()
        self.assertEqual((tarea.titulo, tarea.estado), ("Renombrada", "pendiente"))
        self.assertNotIn("estado", FormularioTarea(membresia=self.mayordomo).fields)

    def test_vencida_y_fecha_pasada(self):
        vieja = self.hacer(fecha_limite=self.hoy - timedelta(days=2))
        self.assertTrue(vieja.vencida)
        vieja.estado = "completada"
        self.assertFalse(vieja.vencida)
        self.client.force_login(self.propietario.usuario)
        datos = {"titulo": "X", "prioridad": "media", "fecha_limite": (self.hoy - timedelta(days=1)).isoformat()}
        self.assertEqual(self.client.post(url("tareas:crear", self.empresa), datos).status_code, 200)

    def test_filtros(self):
        self.hacer("Abierta una", finca=self.norte, asignada_a=self.trabajador)
        self.hacer("Hecha una", finca=self.norte, estado="completada")
        self.client.force_login(self.trabajador.usuario)
        abiertas = self.client.get(url("tareas:lista", self.empresa), {"estado": "abiertas"})
        self.assertContains(abiertas, "Abierta una")
        self.assertNotContains(abiertas, "Hecha una")
        mias = self.client.get(url("tareas:lista", self.empresa), {"mias": "on"})
        self.assertContains(mias, "Abierta una")
        self.assertNotContains(mias, "Hecha una")
