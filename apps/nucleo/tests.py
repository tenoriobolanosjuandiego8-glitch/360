"""Pruebas de aislamiento multiempresa y de permisos por rol (a nivel de URL y de modelo)."""
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.empresas.models import Membresia
from apps.empresas.roles import Rol
from apps.fincas.models import AccesoFinca, Finca
from apps.ganaderia.models import Animal

from .utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca, hacer_usuario


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class AislamientoPorUrlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empresa_a, cls.propietario_a = hacer_empresa("Ganadería A")
        cls.empresa_b, cls.propietario_b = hacer_empresa("Ganadería B")
        cls.finca_a = hacer_finca(cls.empresa_a, "Finca Alfa")
        cls.finca_b = hacer_finca(cls.empresa_b, "Finca Beta")
        cls.animal_a = hacer_animal(cls.empresa_a, cls.finca_a, "A-001")
        cls.animal_b = hacer_animal(cls.empresa_b, cls.finca_b, "B-001")

    def ingresar_como_a(self):
        self.client.force_login(self.propietario_a.usuario)

    def test_anonimo_es_enviado_al_ingreso(self):
        respuesta = self.client.get(url("fincas:lista", self.empresa_a))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse("cuentas:ingresar"), respuesta["Location"])

    def test_quien_no_es_miembro_recibe_404_en_todas_las_urls_de_otra_empresa(self):
        self.ingresar_como_a()
        for nombre in (
            "empresas:inicio", "fincas:lista", "ganaderia:lista", "fincas:crear",
            "empresas:miembros", "empresas:invitaciones", "empresas:invitar",
            "empresas:configuracion", "auditoria:actividad", "empresas:transferir_propiedad",
        ):
            with self.subTest(nombre=nombre):
                self.assertEqual(self.client.get(url(nombre, self.empresa_b)).status_code, 404)

    def test_id_de_finca_ajena_por_url_propia_da_404(self):
        self.ingresar_como_a()
        self.assertEqual(self.client.get(url("fincas:detalle", self.empresa_a, pk=self.finca_b.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("fincas:editar", self.empresa_a, pk=self.finca_b.pk)).status_code, 404)

    def test_id_de_animal_ajeno_por_url_propia_da_404(self):
        self.ingresar_como_a()
        self.assertEqual(self.client.get(url("ganaderia:detalle", self.empresa_a, pk=self.animal_b.pk)).status_code, 404)

    def test_id_de_finca_ajena_por_url_ajena_da_404(self):
        self.ingresar_como_a()
        self.assertEqual(self.client.get(url("fincas:detalle", self.empresa_b, pk=self.finca_b.pk)).status_code, 404)

    def test_no_se_puede_editar_una_finca_ajena_por_post(self):
        self.ingresar_como_a()
        datos = {"nombre": "Robada", "estado": "activa"}
        respuesta = self.client.post(url("fincas:editar", self.empresa_a, pk=self.finca_b.pk), datos)
        self.assertEqual(respuesta.status_code, 404)
        self.finca_b.refresh_from_db()
        self.assertEqual(self.finca_b.nombre, "Finca Beta")

    def test_las_listas_solo_muestran_datos_de_la_propia_empresa(self):
        self.ingresar_como_a()
        fincas = self.client.get(url("fincas:lista", self.empresa_a))
        self.assertContains(fincas, "Finca Alfa")
        self.assertNotContains(fincas, "Finca Beta")
        animales = self.client.get(url("ganaderia:lista", self.empresa_a))
        self.assertContains(animales, "A-001")
        self.assertNotContains(animales, "B-001")

    def test_la_busqueda_no_filtra_animales_de_otra_empresa(self):
        self.ingresar_como_a()
        respuesta = self.client.get(url("ganaderia:lista", self.empresa_a), {"q": "B-001"})
        self.assertNotContains(respuesta, "B-001</a>")

    def test_superusuario_de_plataforma_no_lee_datos_de_empresas(self):
        admin = hacer_usuario(is_superuser=True, es_staff=True)
        self.client.force_login(admin)
        self.assertEqual(self.client.get(url("fincas:lista", self.empresa_a)).status_code, 404)

    def test_membresia_suspendida_pierde_el_acceso(self):
        miembro = agregar_miembro(self.empresa_a, Rol.ADMINISTRADOR)
        miembro.estado = Membresia.Estado.SUSPENDIDA
        miembro.save()
        self.client.force_login(miembro.usuario)
        self.assertEqual(self.client.get(url("fincas:lista", self.empresa_a)).status_code, 404)

    def test_empresa_suspendida_queda_bloqueada(self):
        empresa, propietario = hacer_empresa("Suspendida")
        empresa.activa = False
        empresa.save()
        self.client.force_login(propietario.usuario)
        self.assertEqual(self.client.get(url("empresas:inicio", empresa)).status_code, 403)

    def test_usuario_en_dos_empresas_tiene_roles_independientes(self):
        usuario = hacer_usuario()
        agregar_miembro(self.empresa_a, Rol.TRABAJADOR, usuario=usuario)
        agregar_miembro(self.empresa_b, Rol.ADMINISTRADOR, usuario=usuario)
        self.client.force_login(usuario)
        self.assertEqual(self.client.get(url("fincas:crear", self.empresa_a)).status_code, 403)
        self.assertEqual(self.client.get(url("fincas:crear", self.empresa_b)).status_code, 200)


class AlcancePorFincaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empresa, cls.propietario = hacer_empresa("Ganadería Uno")
        cls.finca1 = hacer_finca(cls.empresa, "Finca Norte")
        cls.finca2 = hacer_finca(cls.empresa, "Finca Sur")
        cls.animal1 = hacer_animal(cls.empresa, cls.finca1, "N-001")
        cls.animal2 = hacer_animal(cls.empresa, cls.finca2, "S-001")
        cls.mayordomo = agregar_miembro(cls.empresa, Rol.MAYORDOMO, fincas=[cls.finca1])

    def test_rol_restringido_solo_ve_sus_fincas(self):
        self.client.force_login(self.mayordomo.usuario)
        fincas = self.client.get(url("fincas:lista", self.empresa))
        self.assertContains(fincas, "Finca Norte")
        self.assertNotContains(fincas, "Finca Sur")
        animales = self.client.get(url("ganaderia:lista", self.empresa))
        self.assertContains(animales, "N-001")
        self.assertNotContains(animales, "S-001")

    def test_rol_restringido_recibe_404_en_finca_y_animal_no_asignados(self):
        self.client.force_login(self.mayordomo.usuario)
        self.assertEqual(self.client.get(url("fincas:detalle", self.empresa, pk=self.finca2.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("ganaderia:detalle", self.empresa, pk=self.animal2.pk)).status_code, 404)
        self.assertEqual(self.client.get(url("fincas:detalle", self.empresa, pk=self.finca1.pk)).status_code, 200)

    def test_roles_con_todas_las_fincas(self):
        for rol in (Rol.ADMINISTRADOR, Rol.FINANCIERO):
            with self.subTest(rol=rol):
                membresia = agregar_miembro(self.empresa, rol)
                self.assertEqual(Finca.objects.para_membresia(membresia).count(), 2)
        self.assertEqual(Finca.objects.para_membresia(self.propietario).count(), 2)

    def test_ayudantes_de_consulta(self):
        self.assertEqual(list(Finca.objects.para_membresia(self.mayordomo)), [self.finca1])
        self.assertEqual(list(Animal.objects.para_membresia(self.mayordomo)), [self.animal1])

    def test_trabajador_sin_fincas_no_ve_nada(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR)
        self.assertEqual(Finca.objects.para_membresia(trabajador).count(), 0)
        self.assertEqual(Animal.objects.para_membresia(trabajador).count(), 0)


class PermisosPorRolTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empresa, cls.propietario = hacer_empresa("Ganadería Roles")
        cls.finca = hacer_finca(cls.empresa, "Finca Roles")
        cls.datos = {"nombre": "Finca Nueva", "departamento": "Cauca", "municipio": "Popayán", "estado": "activa"}

    def crear_como(self, rol):
        membresia = agregar_miembro(self.empresa, rol, fincas=[self.finca])
        self.client.force_login(membresia.usuario)
        return self.client.post(url("fincas:crear", self.empresa), self.datos)

    def test_roles_sin_permiso_de_administrar_fincas_reciben_403(self):
        for rol in (Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR, Rol.FINANCIERO):
            with self.subTest(rol=rol):
                self.assertEqual(self.crear_como(rol).status_code, 403)
        self.assertFalse(Finca.objects.filter(nombre="Finca Nueva").exists())

    def test_administrador_puede_crear_fincas(self):
        self.assertEqual(self.crear_como(Rol.ADMINISTRADOR).status_code, 302)
        self.assertTrue(Finca.objects.filter(empresa=self.empresa, nombre="Finca Nueva").exists())

    def test_financiero_no_ve_animales(self):
        membresia = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.client.force_login(membresia.usuario)
        self.assertEqual(self.client.get(url("ganaderia:lista", self.empresa)).status_code, 403)

    def test_solo_propietario_y_administrador_ven_equipo_e_invitaciones(self):
        for rol in (Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR, Rol.FINANCIERO):
            with self.subTest(rol=rol):
                membresia = agregar_miembro(self.empresa, rol)
                self.client.force_login(membresia.usuario)
                for nombre in ("empresas:miembros", "empresas:invitaciones", "empresas:invitar",
                               "empresas:configuracion", "auditoria:actividad"):
                    self.assertEqual(self.client.get(url(nombre, self.empresa)).status_code, 403, nombre)

    def test_solo_el_propietario_ve_la_transferencia_de_propiedad(self):
        admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)
        self.client.force_login(admin.usuario)
        self.assertEqual(self.client.get(url("empresas:transferir_propiedad", self.empresa)).status_code, 403)
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.client.get(url("empresas:transferir_propiedad", self.empresa)).status_code, 200)

    def test_post_no_puede_inyectar_otra_empresa(self):
        otra, _ = hacer_empresa("Otra")
        self.client.force_login(self.propietario.usuario)
        datos = {**self.datos, "empresa": otra.pk, "empresa_id": otra.pk}
        self.assertEqual(self.client.post(url("fincas:crear", self.empresa), datos).status_code, 302)
        self.assertEqual(Finca.objects.get(nombre="Finca Nueva").empresa_id, self.empresa.id)

    def test_responsable_de_otra_empresa_es_rechazado(self):
        _, propietario_ajeno = hacer_empresa("Otra 2")
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(
            url("fincas:crear", self.empresa), {**self.datos, "responsable": propietario_ajeno.pk}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Finca.objects.filter(nombre="Finca Nueva").exists())

    def test_nombre_de_finca_repetido_en_la_misma_empresa_es_rechazado(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("fincas:crear", self.empresa), {**self.datos, "nombre": "finca roles"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Finca.objects.filter(empresa=self.empresa).count(), 1)

    def test_mismo_nombre_de_finca_se_permite_en_otra_empresa(self):
        otra, _ = hacer_empresa("Otra 3")
        hacer_finca(otra, "Finca Roles")

    def test_editar_finca_propia(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(
            url("fincas:editar", self.empresa, pk=self.finca.pk),
            {**self.datos, "nombre": "Finca Renombrada"},
        )
        self.assertEqual(respuesta.status_code, 302)
        self.finca.refresh_from_db()
        self.assertEqual(self.finca.nombre, "Finca Renombrada")


class AislamientoEnModelosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empresa_a, cls.propietario_a = hacer_empresa("Modelo A")
        cls.empresa_b, cls.propietario_b = hacer_empresa("Modelo B")
        cls.finca_a = hacer_finca(cls.empresa_a, "FA")
        cls.finca_b = hacer_finca(cls.empresa_b, "FB")

    def test_animal_no_puede_usar_finca_de_otra_empresa(self):
        with self.assertRaises(ValidationError):
            Animal.objects.create(empresa=self.empresa_a, finca=self.finca_b, numero_arete="X-1")

    def test_padres_del_animal_deben_ser_de_la_misma_empresa(self):
        madre_ajena = hacer_animal(self.empresa_b, self.finca_b, "M-B")
        with self.assertRaises(ValidationError):
            Animal.objects.create(
                empresa=self.empresa_a, finca=self.finca_a, numero_arete="X-2", madre=madre_ajena
            )

    def test_animal_no_puede_ser_su_propio_padre(self):
        animal = hacer_animal(self.empresa_a, self.finca_a, "SOLO-1")
        animal.madre = animal
        with self.assertRaises(ValidationError):
            animal.save()

    def test_responsable_de_finca_debe_ser_de_la_misma_empresa(self):
        with self.assertRaises(ValidationError):
            Finca.objects.create(empresa=self.empresa_a, nombre="Con responsable ajeno", responsable=self.propietario_b)

    def test_acceso_a_finca_no_cruza_empresas(self):
        with self.assertRaises(ValidationError):
            AccesoFinca.objects.create(membresia=self.propietario_a, finca=self.finca_b)

    def test_arete_unico_solo_dentro_de_la_empresa(self):
        hacer_animal(self.empresa_a, self.finca_a, "DUP-1")
        hacer_animal(self.empresa_b, self.finca_b, "DUP-1")  # otra empresa: permitido
        with self.assertRaises(IntegrityError), transaction.atomic():
            hacer_animal(self.empresa_a, self.finca_a, "DUP-1")
