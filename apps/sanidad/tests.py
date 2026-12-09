from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria
from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import (
    agregar_miembro, hacer_animal, hacer_empresa, hacer_finca, hacer_lote,
)

from . import servicios
from .models import EventoSanitario


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


class BaseSanidad(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Sanidad")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.animal = hacer_animal(self.empresa, self.norte, "S-1")
        self.hoy = timezone.localdate()
        self.veterinario = agregar_miembro(self.empresa, Rol.VETERINARIO, fincas=[self.norte])

    def datos(self, animal=None, **extra):
        datos = {
            "animal": (animal or self.animal).pk, "tipo": "vacunacion", "fecha": self.hoy.isoformat(),
            "producto": "Aftosa", "dosis": "2 ml", "periodo_retiro_dias": 0,
        }
        datos.update(extra)
        return datos

    def crear(self, usuario, **extra):
        self.client.force_login(usuario)
        return self.client.post(url("sanidad:crear", self.empresa), self.datos(**extra))


class EventosSanitariosTests(BaseSanidad):
    def test_veterinario_registra_y_queda_auditoria(self):
        respuesta = self.crear(self.veterinario.usuario)
        self.assertRedirects(respuesta, url("sanidad:lista", self.empresa))
        evento = EventoSanitario.objects.get()
        self.assertEqual((evento.empresa, evento.animal, evento.registrado_por), (self.empresa, self.animal, self.veterinario.usuario))
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=self.empresa, accion="sanidad.creado").exists())

    def test_roles_sin_permiso(self):
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.client.force_login(mayordomo.usuario)
        self.assertEqual(self.client.get(url("sanidad:lista", self.empresa)).status_code, 200)  # puede ver
        self.assertEqual(self.crear(mayordomo.usuario).status_code, 403)
        for rol in (Rol.TRABAJADOR, Rol.FINANCIERO):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            self.assertEqual(self.client.get(url("sanidad:lista", self.empresa)).status_code, 403)
            self.assertEqual(self.crear(miembro.usuario).status_code, 403)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_sin_sesion_redirige(self):
        self.assertEqual(self.client.get(url("sanidad:lista", self.empresa)).status_code, 302)

    def test_veterinario_no_registra_en_animales_de_otra_finca(self):
        ajeno = hacer_animal(self.empresa, self.sur, "S-SUR")
        self.assertEqual(self.crear(self.veterinario.usuario, animal=ajeno).status_code, 200)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_no_se_registra_en_animales_de_otra_empresa(self):
        otra, _ = hacer_empresa("Otra")
        ajeno = hacer_animal(otra, hacer_finca(otra), "AJ-1")
        self.assertEqual(self.crear(self.propietario.usuario, animal=ajeno).status_code, 200)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_animal_que_ya_salio_no_recibe_eventos(self):
        vendido = hacer_animal(self.empresa, self.norte, "VEND", estado="vendido")
        self.assertEqual(self.crear(self.propietario.usuario, animal=vendido).status_code, 200)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_la_empresa_no_se_inyecta_por_post(self):
        otra, _ = hacer_empresa("Otra 2")
        self.crear(self.propietario.usuario, empresa=otra.pk)
        self.assertEqual(EventoSanitario.objects.get().empresa, self.empresa)

    def test_validaciones(self):
        manana = (self.hoy + timedelta(days=1)).isoformat()
        casos = {
            "vacuna sin producto": {"producto": ""},
            "tratamiento sin diagnóstico": {"tipo": "tratamiento", "producto": "Penicilina"},
            "fecha futura": {"fecha": manana},
            "próxima antes de la aplicación": {"proxima_fecha": (self.hoy - timedelta(days=2)).isoformat()},
            "retiro excesivo": {"periodo_retiro_dias": 400},
        }
        for nombre, extra in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.crear(self.propietario.usuario, **extra).status_code, 200)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_no_antes_del_nacimiento(self):
        joven = hacer_animal(self.empresa, self.norte, "JOVEN", fecha_nacimiento=self.hoy - timedelta(days=10))
        antes = (self.hoy - timedelta(days=30)).isoformat()
        self.assertEqual(self.crear(self.propietario.usuario, animal=joven, fecha=antes).status_code, 200)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_retiro_calculado(self):
        evento = EventoSanitario.objects.create(
            empresa=self.empresa, animal=self.animal, tipo="tratamiento", fecha=self.hoy - timedelta(days=2),
            diagnostico="Mastitis", periodo_retiro_dias=5,
        )
        self.assertEqual(evento.fin_de_retiro, self.hoy + timedelta(days=3))
        self.assertTrue(evento.en_retiro)
        evento.periodo_retiro_dias = 1
        self.assertFalse(evento.en_retiro)
        evento.periodo_retiro_dias = 0
        self.assertIsNone(evento.fin_de_retiro)

    def test_el_modelo_rechaza_animal_de_otra_empresa(self):
        otra, _ = hacer_empresa("Otra 3")
        ajeno = hacer_animal(otra, hacer_finca(otra))
        with self.assertRaises(ValidationError):
            EventoSanitario.objects.create(empresa=self.empresa, animal=ajeno, tipo="otro", fecha=self.hoy)

    def test_editar_conserva_el_animal_y_respeta_el_alcance(self):
        evento = EventoSanitario.objects.create(empresa=self.empresa, animal=self.animal, tipo="otro", fecha=self.hoy)
        otro = hacer_animal(self.empresa, self.norte, "OTRO")
        self.client.force_login(self.veterinario.usuario)
        ruta = url("sanidad:editar", self.empresa, pk=evento.pk)
        self.client.post(ruta, self.datos(animal=otro, tipo="otro", producto="", dosis="Nota nueva"))
        evento.refresh_from_db()
        self.assertEqual((evento.animal, evento.dosis), (self.animal, "Nota nueva"))
        # un veterinario de otra finca no lo ve
        sur = agregar_miembro(self.empresa, Rol.VETERINARIO, fincas=[self.sur])
        self.client.force_login(sur.usuario)
        self.assertEqual(self.client.get(ruta).status_code, 404)

    def test_editar_evento_de_otra_empresa_da_404(self):
        otra, propietario_ajeno = hacer_empresa("Otra 4")
        ajeno = hacer_animal(otra, hacer_finca(otra), "AJ-2")
        evento = EventoSanitario.objects.create(empresa=otra, animal=ajeno, tipo="otro", fecha=self.hoy)
        self.client.force_login(self.propietario.usuario)
        self.assertEqual(self.client.get(url("sanidad:editar", self.empresa, pk=evento.pk)).status_code, 404)

    def test_la_lista_solo_trae_lo_de_la_empresa_y_las_fincas_del_usuario(self):
        sur = hacer_animal(self.empresa, self.sur, "S-SUR2")
        EventoSanitario.objects.create(empresa=self.empresa, animal=self.animal, tipo="otro", fecha=self.hoy, dosis="visible")
        EventoSanitario.objects.create(empresa=self.empresa, animal=sur, tipo="otro", fecha=self.hoy, dosis="del-sur")
        otra, _ = hacer_empresa("Otra 5")
        EventoSanitario.objects.create(empresa=otra, animal=hacer_animal(otra, hacer_finca(otra), "AJ-3"), tipo="otro", fecha=self.hoy, dosis="ajeno")
        self.client.force_login(self.veterinario.usuario)
        pagina = self.client.get(url("sanidad:lista", self.empresa))
        self.assertContains(pagina, "visible")
        self.assertNotContains(pagina, "del-sur")
        self.assertNotContains(pagina, "ajeno")
        self.client.force_login(self.propietario.usuario)
        self.assertContains(self.client.get(url("sanidad:lista", self.empresa)), "del-sur")

    def test_filtro_por_tipo_y_fechas(self):
        EventoSanitario.objects.create(empresa=self.empresa, animal=self.animal, tipo="vacunacion", fecha=self.hoy, producto="VAC-X")
        EventoSanitario.objects.create(empresa=self.empresa, animal=self.animal, tipo="examen", fecha=self.hoy - timedelta(days=60), producto="EXA-Y")
        self.client.force_login(self.propietario.usuario)
        por_tipo = self.client.get(url("sanidad:lista", self.empresa), {"tipo": "examen"})
        self.assertContains(por_tipo, "EXA-Y")
        self.assertNotContains(por_tipo, "VAC-X")
        por_fecha = self.client.get(url("sanidad:lista", self.empresa), {"desde": (self.hoy - timedelta(days=7)).isoformat()})
        self.assertContains(por_fecha, "VAC-X")
        self.assertNotContains(por_fecha, "EXA-Y")


class AplicacionEnLoteTests(BaseSanidad):
    def setUp(self):
        super().setUp()
        self.lote = hacer_lote(self.empresa, self.norte, "Levante")
        self.a1 = hacer_animal(self.empresa, self.norte, "L-1", lote=self.lote)
        self.a2 = hacer_animal(self.empresa, self.norte, "L-2", lote=self.lote)
        self.vendido = hacer_animal(self.empresa, self.norte, "L-V", lote=self.lote, estado="vendido")
        self.nacido_despues = hacer_animal(
            self.empresa, self.norte, "L-N", lote=self.lote, fecha_nacimiento=self.hoy
        )

    def aplicar(self, usuario, lote=None, **extra):
        self.client.force_login(usuario)
        datos = {
            "lote": (lote or self.lote).pk, "tipo": "vacunacion", "fecha": (self.hoy - timedelta(days=1)).isoformat(),
            "producto": "Brucelosis", "periodo_retiro_dias": 0,
        }
        datos.update(extra)
        return self.client.post(url("sanidad:aplicar_lote", self.empresa), datos)

    def test_aplica_a_activos_y_omite_nacidos_despues(self):
        respuesta = self.aplicar(self.veterinario.usuario)
        self.assertRedirects(respuesta, url("sanidad:lista", self.empresa))
        animales = set(EventoSanitario.objects.values_list("animal__numero_arete", flat=True))
        self.assertEqual(animales, {"L-1", "L-2"})
        self.assertTrue(RegistroAuditoria.objects.filter(accion="sanidad.aplicado_en_lote").exists())

    def test_lote_de_otra_empresa_o_finca_ajena_se_rechaza(self):
        otra, _ = hacer_empresa("Otra")
        lote_ajeno = hacer_lote(otra, hacer_finca(otra))
        self.assertEqual(self.aplicar(self.propietario.usuario, lote=lote_ajeno).status_code, 200)
        lote_sur = hacer_lote(self.empresa, self.sur)
        self.assertEqual(self.aplicar(self.veterinario.usuario, lote=lote_sur).status_code, 200)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_sin_permiso_no_aplica(self):
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])
        self.assertEqual(self.aplicar(mayordomo.usuario).status_code, 403)
        self.assertFalse(EventoSanitario.objects.exists())

    def test_el_servicio_tambien_comprueba_el_alcance(self):
        from django.core.exceptions import PermissionDenied
        lote_sur = hacer_lote(self.empresa, self.sur)
        with self.assertRaises(PermissionDenied):
            servicios.aplicar_en_lote(
                lote=lote_sur, membresia=self.veterinario,
                datos={"tipo": "otro", "fecha": self.hoy},
            )

    def test_lote_vacio_da_error(self):
        vacio = hacer_lote(self.empresa, self.norte, "Vacío")
        self.assertEqual(self.aplicar(self.veterinario.usuario, lote=vacio).status_code, 200)
