from datetime import timedelta

from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria
from apps.fincas.models import AccesoFinca
from apps.nucleo.utilidades_pruebas import CLAVE, agregar_miembro, hacer_empresa, hacer_finca, hacer_usuario

from . import servicios
from .models import Invitacion, Membresia
from .roles import Rol


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class CreacionDeEmpresaTests(TestCase):
    def test_quien_crea_queda_como_propietario_y_se_audita(self):
        empresa, propietario = hacer_empresa("Ganadería El Roble")
        self.assertEqual(propietario.rol, Rol.PROPIETARIO)
        self.assertTrue(propietario.esta_activa)
        self.assertTrue(empresa.slug.startswith("ganaderia-el-roble"))
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=empresa, accion="empresa.creada").exists())

    def test_los_slugs_son_unicos(self):
        empresa1, _ = hacer_empresa("Mismo Nombre")
        empresa2, _ = hacer_empresa("Mismo Nombre")
        self.assertNotEqual(empresa1.slug, empresa2.slug)

    def test_solo_un_propietario_activo_por_empresa(self):
        empresa, _ = hacer_empresa()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membresia.objects.create(usuario=hacer_usuario(), empresa=empresa, rol=Rol.PROPIETARIO)

    def test_vista_de_crear_empresa(self):
        usuario = hacer_usuario()
        self.client.force_login(usuario)
        respuesta = self.client.post(
            reverse("empresas:crear"),
            {"nombre": "Hacienda San José", "nit": "900123456", "departamento": "Cauca", "municipio": "Popayán"},
        )
        membresia = Membresia.objects.get(usuario=usuario)
        self.assertRedirects(respuesta, reverse("empresas:inicio", kwargs={"slug_empresa": membresia.empresa.slug}))
        self.assertEqual(membresia.rol, Rol.PROPIETARIO)

    def test_seleccionar_redirige_segun_cantidad_de_empresas(self):
        usuario = hacer_usuario()
        self.client.force_login(usuario)
        self.assertRedirects(self.client.get(reverse("empresas:seleccionar")), reverse("empresas:comenzar"))
        empresa1, _ = hacer_empresa(propietario=usuario)
        self.assertRedirects(
            self.client.get(reverse("empresas:seleccionar")),
            reverse("empresas:inicio", kwargs={"slug_empresa": empresa1.slug}),
        )
        hacer_empresa(propietario=usuario)
        self.assertEqual(self.client.get(reverse("empresas:seleccionar")).status_code, 200)

    def test_configuracion_actualiza_la_empresa_activa_y_audita(self):
        empresa, propietario = hacer_empresa("Antes")
        self.client.force_login(propietario.usuario)
        datos = {"nombre": "Después", "razon_social": "", "nit": "", "descripcion": "", "telefono": "",
                 "correo": "", "direccion": "", "departamento": "", "municipio": ""}
        self.client.post(url("empresas:configuracion", empresa), datos)
        empresa.refresh_from_db()
        self.assertEqual(empresa.nombre, "Después")
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=empresa, accion="empresa.actualizada").exists())

    def test_inicio_muestra_primeros_pasos_a_quien_administra(self):
        empresa, propietario = hacer_empresa("Con pasos")
        self.client.force_login(propietario.usuario)
        respuesta = self.client.get(url("empresas:inicio", empresa))
        self.assertContains(respuesta, "Crear la primera finca")
        self.assertContains(respuesta, "Invitar a tu equipo")


class InvitacionesTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Empresa Invitaciones")
        self.finca = hacer_finca(self.empresa, "Finca I")
        self.admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)

    def invitar(self, correo="nuevo@ejemplo.test", rol=Rol.TRABAJADOR, por=None, fincas=()):
        return servicios.crear_invitacion(
            empresa=self.empresa, por_membresia=por or self.propietario, correo=correo, rol=rol, fincas=fincas
        )

    def test_aceptar_crea_membresia_con_el_rol_y_las_fincas_asignadas(self):
        usuario = hacer_usuario("nuevo@ejemplo.test")
        invitacion = self.invitar(fincas=[self.finca])
        membresia = servicios.aceptar_invitacion(usuario=usuario, codigo=invitacion.codigo)
        self.assertEqual(membresia.rol, Rol.TRABAJADOR)
        self.assertNotEqual(membresia.rol, Rol.PROPIETARIO)
        self.assertTrue(AccesoFinca.objects.filter(membresia=membresia, finca=self.finca).exists())
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.estado, Invitacion.Estado.ACEPTADA)

    def test_aceptar_por_token_y_codigo_sin_distinguir_mayusculas(self):
        usuario = hacer_usuario("token@ejemplo.test")
        invitacion = self.invitar("token@ejemplo.test", fincas=[self.finca])
        servicios.aceptar_invitacion(usuario=usuario, token=invitacion.token)
        otro = hacer_usuario("codigo@ejemplo.test")
        segunda = self.invitar("codigo@ejemplo.test", fincas=[self.finca])
        servicios.aceptar_invitacion(usuario=otro, codigo=f" {segunda.codigo.lower()} ")

    def test_correo_distinto_no_puede_usar_la_invitacion(self):
        invitacion = self.invitar("destinatario@ejemplo.test", fincas=[self.finca])
        intruso = hacer_usuario("intruso@ejemplo.test")
        with self.assertRaises(ValidationError):
            servicios.aceptar_invitacion(usuario=intruso, codigo=invitacion.codigo)
        self.assertFalse(Membresia.objects.filter(usuario=intruso).exists())

    def test_codigo_inexistente_da_el_mismo_error_generico(self):
        with self.assertRaises(ValidationError) as contexto:
            servicios.aceptar_invitacion(usuario=hacer_usuario(), codigo="NOEXISTE")
        self.assertEqual(contexto.exception.messages[0], servicios.INVITACION_NO_VALIDA)

    def test_vencida_y_revocada_se_rechazan(self):
        usuario = hacer_usuario("vence@ejemplo.test")
        invitacion = self.invitar("vence@ejemplo.test", fincas=[self.finca])
        invitacion.vence_en = timezone.now() - timedelta(days=1)
        invitacion.save()
        with self.assertRaises(ValidationError):
            servicios.aceptar_invitacion(usuario=usuario, codigo=invitacion.codigo)

        otro = hacer_usuario("revoca@ejemplo.test")
        segunda = self.invitar("revoca@ejemplo.test", fincas=[self.finca])
        servicios.revocar_invitacion(invitacion=segunda, por_membresia=self.propietario)
        with self.assertRaises(ValidationError):
            servicios.aceptar_invitacion(usuario=otro, codigo=segunda.codigo)

    def test_no_se_usa_dos_veces(self):
        usuario = hacer_usuario("una@ejemplo.test")
        invitacion = self.invitar("una@ejemplo.test", fincas=[self.finca])
        servicios.aceptar_invitacion(usuario=usuario, codigo=invitacion.codigo)
        with self.assertRaises(ValidationError):
            servicios.aceptar_invitacion(usuario=usuario, codigo=invitacion.codigo)

    def test_rechazar_invitacion(self):
        usuario = hacer_usuario("rechaza@ejemplo.test")
        invitacion = self.invitar("rechaza@ejemplo.test", fincas=[self.finca])
        servicios.rechazar_invitacion(usuario=usuario, token=invitacion.token)
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.estado, Invitacion.Estado.RECHAZADA)
        with self.assertRaises(ValidationError):
            servicios.aceptar_invitacion(usuario=usuario, token=invitacion.token)

    def test_nunca_se_invita_como_propietario(self):
        with self.assertRaises(ValidationError):
            self.invitar(rol=Rol.PROPIETARIO)

    def test_solo_el_propietario_invita_administradores(self):
        with self.assertRaises(PermissionDenied):
            self.invitar(rol=Rol.ADMINISTRADOR, por=self.admin)
        self.invitar("admin2@ejemplo.test", rol=Rol.ADMINISTRADOR, por=self.propietario)

    def test_roles_sin_permiso_no_invitan(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR)
        with self.assertRaises(PermissionDenied):
            self.invitar(por=trabajador)

    def test_finca_de_otra_empresa_es_rechazada(self):
        otra, _ = hacer_empresa("Otra")
        finca_ajena = hacer_finca(otra, "Finca ajena")
        with self.assertRaises(ValidationError):
            self.invitar(fincas=[finca_ajena])

    def test_directivo_de_otra_empresa_no_invita_aqui(self):
        _, propietario_ajeno = hacer_empresa("Otra 2")
        with self.assertRaises(PermissionDenied):
            servicios.crear_invitacion(
                empresa=self.empresa, por_membresia=propietario_ajeno, correo="x@ejemplo.test", rol=Rol.TRABAJADOR
            )

    def test_invitacion_pendiente_repetida_se_rechaza(self):
        self.invitar("dup@ejemplo.test", fincas=[self.finca])
        with self.assertRaises(ValidationError):
            self.invitar("dup@ejemplo.test", fincas=[self.finca])

    def test_quien_ya_es_miembro_no_se_invita(self):
        with self.assertRaises(ValidationError):
            self.invitar(self.admin.usuario.correo, rol=Rol.TRABAJADOR)

    def test_reincorporar_a_alguien_retirado_no_conserva_fincas_viejas(self):
        usuario = hacer_usuario("vuelve@ejemplo.test")
        primera = self.invitar("vuelve@ejemplo.test", fincas=[self.finca])
        membresia = servicios.aceptar_invitacion(usuario=usuario, codigo=primera.codigo)
        servicios.retirar_miembro(membresia=membresia, por_membresia=self.propietario)
        otra_finca = hacer_finca(self.empresa, "Finca II")
        segunda = self.invitar("vuelve@ejemplo.test", fincas=[otra_finca])
        membresia = servicios.aceptar_invitacion(usuario=usuario, codigo=segunda.codigo)
        self.assertEqual(list(membresia.ids_fincas_accesibles()), [otra_finca.pk])


class VistasDeInvitacionTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Empresa Vistas")
        self.finca = hacer_finca(self.empresa, "Finca V")

    def test_invitar_crea_invitacion_y_envia_correo_con_enlace_y_codigo(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("empresas:invitar", self.empresa), {
            "correo": "Peon@Ejemplo.test", "rol": Rol.TRABAJADOR, "fincas": [self.finca.pk],
        })
        self.assertEqual(respuesta.status_code, 200)
        invitacion = Invitacion.objects.get(empresa=self.empresa)
        self.assertEqual(invitacion.correo, "peon@ejemplo.test")
        self.assertContains(respuesta, invitacion.codigo)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(invitacion.codigo, mail.outbox[0].body)
        self.assertIn(invitacion.token, mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].to, ["peon@ejemplo.test"])

    def test_el_formulario_no_ofrece_el_rol_propietario(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.get(url("empresas:invitar", self.empresa))
        self.assertNotContains(respuesta, 'value="propietario"')

    def test_el_administrador_no_ve_la_opcion_administrador(self):
        admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)
        self.client.force_login(admin.usuario)
        respuesta = self.client.get(url("empresas:invitar", self.empresa))
        self.assertNotContains(respuesta, 'value="administrador"')
        self.assertContains(respuesta, 'value="trabajador"')

    def test_enviar_rol_propietario_por_post_es_rechazado(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("empresas:invitar", self.empresa), {
            "correo": "x@ejemplo.test", "rol": Rol.PROPIETARIO,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Invitacion.objects.exists())

    def test_rol_restringido_exige_al_menos_una_finca(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("empresas:invitar", self.empresa), {
            "correo": "sinfinca@ejemplo.test", "rol": Rol.TRABAJADOR,
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Invitacion.objects.exists())

    def test_fincas_de_otra_empresa_no_son_opcion_valida(self):
        otra, _ = hacer_empresa("Otra")
        finca_ajena = hacer_finca(otra, "Ajena")
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("empresas:invitar", self.empresa), {
            "correo": "x@ejemplo.test", "rol": Rol.TRABAJADOR, "fincas": [finca_ajena.pk],
        })
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Invitacion.objects.exists())

    def test_unirse_con_codigo(self):
        invitacion = servicios.crear_invitacion(
            empresa=self.empresa, por_membresia=self.propietario, correo="vet@ejemplo.test",
            rol=Rol.VETERINARIO, fincas=[self.finca],
        )
        usuario = hacer_usuario("vet@ejemplo.test")
        self.client.force_login(usuario)
        respuesta = self.client.post(reverse("empresas:unirse"), {"codigo": invitacion.codigo})
        self.assertRedirects(respuesta, reverse("empresas:inicio", kwargs={"slug_empresa": self.empresa.slug}))
        self.assertEqual(Membresia.objects.get(usuario=usuario).rol, Rol.VETERINARIO)

    def test_unirse_con_codigo_malo_muestra_el_error(self):
        self.client.force_login(hacer_usuario())
        respuesta = self.client.post(reverse("empresas:unirse"), {"codigo": "INVALIDO"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, servicios.INVITACION_NO_VALIDA)

    def test_enlace_de_invitacion_aceptar(self):
        invitacion = servicios.crear_invitacion(
            empresa=self.empresa, por_membresia=self.propietario, correo="enlace@ejemplo.test",
            rol=Rol.TRABAJADOR, fincas=[self.finca],
        )
        usuario = hacer_usuario("enlace@ejemplo.test")
        self.client.force_login(usuario)
        direccion = reverse("empresas:invitacion_enlace", kwargs={"token": invitacion.token})
        self.assertContains(self.client.get(direccion), "Aceptar invitación")
        respuesta = self.client.post(direccion, {"accion": "aceptar"})
        self.assertRedirects(respuesta, reverse("empresas:inicio", kwargs={"slug_empresa": self.empresa.slug}))
        self.assertTrue(Membresia.objects.filter(usuario=usuario, empresa=self.empresa).exists())

    def test_enlace_de_invitacion_con_otra_cuenta_no_revela_datos(self):
        invitacion = servicios.crear_invitacion(
            empresa=self.empresa, por_membresia=self.propietario, correo="otro@ejemplo.test",
            rol=Rol.TRABAJADOR, fincas=[self.finca],
        )
        self.client.force_login(hacer_usuario("intruso@ejemplo.test"))
        direccion = reverse("empresas:invitacion_enlace", kwargs={"token": invitacion.token})
        respuesta = self.client.get(direccion)
        self.assertContains(respuesta, "no está disponible")
        self.assertNotContains(respuesta, self.empresa.nombre)

    def test_enlace_de_invitacion_exige_sesion(self):
        direccion = reverse("empresas:invitacion_enlace", kwargs={"token": "cualquiera"})
        respuesta = self.client.get(direccion)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse("cuentas:ingresar"), respuesta["Location"])

    def test_revocar_por_vista_y_no_se_puede_revocar_la_de_otra_empresa(self):
        invitacion = servicios.crear_invitacion(
            empresa=self.empresa, por_membresia=self.propietario, correo="r@ejemplo.test",
            rol=Rol.TRABAJADOR, fincas=[self.finca],
        )
        otra, propietario_ajeno = hacer_empresa("Otra 3")
        self.client.force_login(propietario_ajeno.usuario)
        respuesta = self.client.post(url("empresas:invitacion_revocar", otra, pk=invitacion.pk))
        self.assertEqual(respuesta.status_code, 404)
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.estado, Invitacion.Estado.PENDIENTE)

        self.client.force_login(self.propietario.usuario)
        self.client.post(url("empresas:invitacion_revocar", self.empresa, pk=invitacion.pk))
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.estado, Invitacion.Estado.REVOCADA)

    def test_revocar_exige_post(self):
        invitacion = servicios.crear_invitacion(
            empresa=self.empresa, por_membresia=self.propietario, correo="g@ejemplo.test",
            rol=Rol.TRABAJADOR, fincas=[self.finca],
        )
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(
            self.client.get(url("empresas:invitacion_revocar", self.empresa, pk=invitacion.pk)).status_code, 405
        )


class ReglasDeMiembrosTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Empresa Reglas")
        self.finca = hacer_finca(self.empresa, "Finca R")
        self.admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)
        self.trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.finca])

    def test_administrador_cambia_rol_y_fincas_de_un_trabajador(self):
        otra = hacer_finca(self.empresa, "Finca R2")
        servicios.actualizar_miembro(
            membresia=self.trabajador, nuevo_rol=Rol.VETERINARIO, fincas=[otra], por_membresia=self.admin
        )
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.rol, Rol.VETERINARIO)
        self.assertEqual(list(self.trabajador.ids_fincas_accesibles()), [otra.pk])

    def test_pasar_a_un_rol_con_todas_las_fincas_limpia_las_asignadas(self):
        servicios.actualizar_miembro(
            membresia=self.trabajador, nuevo_rol=Rol.FINANCIERO, fincas=[self.finca], por_membresia=self.admin
        )
        self.assertFalse(self.trabajador.acceso_fincas.exists())

    def test_nadie_se_vuelve_propietario_cambiando_el_rol(self):
        with self.assertRaises(ValidationError):
            servicios.actualizar_miembro(
                membresia=self.admin, nuevo_rol=Rol.PROPIETARIO, fincas=[], por_membresia=self.propietario
            )
        with self.assertRaises(ValidationError):
            servicios.actualizar_miembro(
                membresia=self.trabajador, nuevo_rol=Rol.PROPIETARIO, fincas=[], por_membresia=self.admin
            )

    def test_un_administrador_no_se_autoasigna_ni_toca_al_propietario(self):
        with self.assertRaises(ValidationError):
            servicios.actualizar_miembro(
                membresia=self.admin, nuevo_rol=Rol.PROPIETARIO, fincas=[], por_membresia=self.admin
            )
        with self.assertRaises(ValidationError):
            servicios.actualizar_miembro(
                membresia=self.propietario, nuevo_rol=Rol.TRABAJADOR, fincas=[self.finca], por_membresia=self.admin
            )

    def test_solo_el_propietario_gestiona_administradores(self):
        otro_admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)
        with self.assertRaises(PermissionDenied):
            servicios.actualizar_miembro(
                membresia=otro_admin, nuevo_rol=Rol.TRABAJADOR, fincas=[self.finca], por_membresia=self.admin
            )
        with self.assertRaises(PermissionDenied):
            servicios.retirar_miembro(membresia=otro_admin, por_membresia=self.admin)
        with self.assertRaises(PermissionDenied):  # tampoco puede ascender a alguien a administrador
            servicios.actualizar_miembro(
                membresia=self.trabajador, nuevo_rol=Rol.ADMINISTRADOR, fincas=[], por_membresia=self.admin
            )

    def test_el_propietario_no_se_puede_retirar(self):
        with self.assertRaises(ValidationError):
            servicios.retirar_miembro(membresia=self.propietario, por_membresia=self.admin)

    def test_retirar_miembro_le_quita_el_acceso_y_las_fincas(self):
        self.finca.responsable = self.trabajador
        self.finca.save()
        servicios.retirar_miembro(membresia=self.trabajador, por_membresia=self.admin)
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.estado, Membresia.Estado.RETIRADA)
        self.assertFalse(self.trabajador.acceso_fincas.exists())
        self.finca.refresh_from_db()
        self.assertIsNone(self.finca.responsable)
        self.client.force_login(self.trabajador.usuario)
        self.assertEqual(self.client.get(url("empresas:inicio", self.empresa)).status_code, 404)

    def test_transferir_propiedad_deja_exactamente_un_propietario(self):
        servicios.transferir_propiedad(propietario_actual=self.propietario, nuevo_propietario=self.admin)
        self.propietario.refresh_from_db()
        self.admin.refresh_from_db()
        self.assertEqual(self.propietario.rol, Rol.ADMINISTRADOR)
        self.assertEqual(self.admin.rol, Rol.PROPIETARIO)
        self.assertEqual(
            Membresia.objects.filter(empresa=self.empresa, rol=Rol.PROPIETARIO, estado="activa").count(), 1
        )

    def test_un_administrador_no_puede_transferir_propiedad(self):
        with self.assertRaises(PermissionDenied):
            servicios.transferir_propiedad(propietario_actual=self.admin, nuevo_propietario=self.trabajador)
        self.propietario.refresh_from_db()
        self.assertEqual(self.propietario.rol, Rol.PROPIETARIO)

    def test_no_se_transfiere_a_miembro_de_otra_empresa_ni_a_retirado(self):
        _, propietario_ajeno = hacer_empresa("Ajena")
        with self.assertRaises(PermissionDenied):
            servicios.transferir_propiedad(propietario_actual=self.propietario, nuevo_propietario=propietario_ajeno)
        servicios.retirar_miembro(membresia=self.trabajador, por_membresia=self.admin)
        self.trabajador.refresh_from_db()
        with self.assertRaises(ValidationError):
            servicios.transferir_propiedad(propietario_actual=self.propietario, nuevo_propietario=self.trabajador)


class VistasDeMiembrosTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Empresa Equipo")
        self.finca = hacer_finca(self.empresa, "Finca E")
        self.admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)
        self.trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.finca])

    def test_lista_de_equipo_muestra_a_los_miembros(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(url("empresas:miembros", self.empresa))
        self.assertContains(respuesta, self.trabajador.usuario.correo)

    def test_editar_miembro_por_vista(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.post(
            url("empresas:miembro_editar", self.empresa, pk=self.trabajador.pk),
            {"rol": Rol.MAYORDOMO, "fincas": [self.finca.pk]},
        )
        self.assertRedirects(respuesta, url("empresas:miembros", self.empresa))
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.rol, Rol.MAYORDOMO)

    def test_no_se_puede_editar_a_un_miembro_de_otra_empresa(self):
        otra, propietario_ajeno = hacer_empresa("Otra")
        self.client.force_login(propietario_ajeno.usuario)
        respuesta = self.client.post(
            url("empresas:miembro_editar", otra, pk=self.trabajador.pk),
            {"rol": Rol.ADMINISTRADOR, "fincas": []},
        )
        self.assertEqual(respuesta.status_code, 404)
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.rol, Rol.TRABAJADOR)

    def test_no_se_puede_retirar_a_un_miembro_de_otra_empresa(self):
        otra, propietario_ajeno = hacer_empresa("Otra 2")
        self.client.force_login(propietario_ajeno.usuario)
        respuesta = self.client.post(url("empresas:miembro_retirar", otra, pk=self.trabajador.pk))
        self.assertEqual(respuesta.status_code, 404)
        self.trabajador.refresh_from_db()
        self.assertTrue(self.trabajador.esta_activa)

    def test_retirar_miembro_por_vista(self):
        self.client.force_login(self.admin.usuario)
        self.client.post(url("empresas:miembro_retirar", self.empresa, pk=self.trabajador.pk))
        self.trabajador.refresh_from_db()
        self.assertEqual(self.trabajador.estado, Membresia.Estado.RETIRADA)

    def test_administrador_no_puede_degradar_a_otro_administrador_por_vista(self):
        otro = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)
        self.client.force_login(self.admin.usuario)
        self.client.post(
            url("empresas:miembro_editar", self.empresa, pk=otro.pk), {"rol": Rol.TRABAJADOR, "fincas": [self.finca.pk]}
        )
        otro.refresh_from_db()
        self.assertEqual(otro.rol, Rol.ADMINISTRADOR)

    def test_el_propietario_se_muestra_sin_formulario_de_edicion(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.get(url("empresas:miembro_editar", self.empresa, pk=self.propietario.pk))
        self.assertContains(respuesta, "no se puede editar ni retirar")

    def test_transferir_propiedad_por_vista_exige_la_contrasena(self):
        self.client.force_login(self.propietario.usuario)
        malo = self.client.post(url("empresas:transferir_propiedad", self.empresa), {
            "nuevo_propietario": self.admin.pk, "clave": "incorrecta", "confirmar": "on",
        })
        self.assertEqual(malo.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, Rol.ADMINISTRADOR)

        bueno = self.client.post(url("empresas:transferir_propiedad", self.empresa), {
            "nuevo_propietario": self.admin.pk, "clave": CLAVE, "confirmar": "on",
        })
        self.assertEqual(bueno.status_code, 302)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, Rol.PROPIETARIO)

    def test_transferir_a_miembro_de_otra_empresa_no_es_opcion_valida(self):
        _, propietario_ajeno = hacer_empresa("Ajena 2")
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.post(url("empresas:transferir_propiedad", self.empresa), {
            "nuevo_propietario": propietario_ajeno.pk, "clave": CLAVE, "confirmar": "on",
        })
        self.assertEqual(respuesta.status_code, 200)
        propietario_ajeno.refresh_from_db()
        self.assertEqual(propietario_ajeno.empresa_id != self.empresa.id, True)
        self.propietario.refresh_from_db()
        self.assertEqual(self.propietario.rol, Rol.PROPIETARIO)
