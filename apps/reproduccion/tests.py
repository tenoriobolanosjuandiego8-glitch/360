from datetime import date, timedelta
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from apps.empresas.roles import Rol
from apps.nucleo.utilidades_pruebas import agregar_miembro, hacer_animal, hacer_empresa, hacer_finca

from . import servicios
from .estado import calcular_estado
from .models import EventoReproductivo


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


def ev(id, tipo, dia, resultado=""):
    return SimpleNamespace(id=id, tipo=tipo, fecha=date(2026, 1, 1) + timedelta(days=dia), resultado=resultado)


class EstadoReproductivoTests(SimpleTestCase):
    HOY = date(2026, 3, 1)

    def estado(self, *eventos, especie="bovino"):
        return calcular_estado(eventos, especie, hoy=self.HOY)

    def test_sin_eventos(self):
        self.assertEqual(self.estado().codigo, "sin_datos")
        self.assertEqual(self.estado(ev(1, "celo", 0), ev(2, "secado", 5)).codigo, "sin_datos")

    def test_servida_gestante_vacia_y_parida(self):
        self.assertEqual(self.estado(ev(1, "inseminacion", 0)).codigo, "servida")
        gestante = self.estado(ev(1, "inseminacion", 0), ev(2, "diagnostico", 40, "gestante"))
        self.assertEqual(gestante.codigo, "gestante")
        self.assertEqual(gestante.fecha_probable_parto, date(2026, 1, 1) + timedelta(days=283))
        self.assertEqual(gestante.dias_para_parto, (gestante.fecha_probable_parto - self.HOY).days)
        self.assertEqual(self.estado(ev(1, "monta", 0), ev(2, "diagnostico", 40, "vacia")).codigo, "vacia")
        self.assertEqual(self.estado(ev(1, "monta", 0), ev(2, "aborto", 50)).codigo, "vacia")
        self.assertEqual(self.estado(ev(1, "monta", 0), ev(2, "parto", 290)).codigo, "parida")

    def test_el_orden_de_llegada_no_importa(self):
        a = self.estado(ev(2, "diagnostico", 40, "gestante"), ev(1, "inseminacion", 0))
        self.assertEqual(a.codigo, "gestante")

    def test_la_fecha_probable_usa_el_servicio_posterior_al_ultimo_parto(self):
        e = self.estado(
            ev(1, "monta", 0), ev(2, "parto", 290), ev(3, "inseminacion", 330), ev(4, "diagnostico", 370, "gestante")
        )
        self.assertEqual(e.fecha_servicio, date(2026, 1, 1) + timedelta(days=330))

    def test_gestacion_segun_la_especie(self):
        e = self.estado(ev(1, "monta", 0), ev(2, "diagnostico", 40, "gestante"), especie="ovino")
        self.assertEqual((e.fecha_probable_parto - e.fecha_servicio).days, 150)

    def test_gestante_sin_servicio_registrado(self):
        e = self.estado(ev(1, "diagnostico", 40, "gestante"))
        self.assertEqual((e.codigo, e.fecha_probable_parto), ("gestante", None))


class EventosReproductivosTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Reproducción")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.vaca = hacer_animal(self.empresa, self.norte, "V-1", sexo="hembra")
        self.toro = hacer_animal(self.empresa, self.norte, "T-1", sexo="macho")
        self.hoy = timezone.localdate()
        self.mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte])

    def crear(self, usuario, **extra):
        datos = {"animal": self.vaca.pk, "tipo": "monta", "fecha": self.hoy.isoformat(), "reproductor": self.toro.pk}
        datos.update(extra)
        self.client.force_login(usuario)
        return self.client.post(url("reproduccion:crear", self.empresa), datos)

    def test_mayordomo_registra_en_su_finca(self):
        self.assertEqual(self.crear(self.mayordomo.usuario).status_code, 302)
        self.assertEqual(EventoReproductivo.objects.get().reproductor, self.toro)

    def test_trabajador_y_financiero_no_acceden(self):
        for rol in (Rol.TRABAJADOR, Rol.FINANCIERO):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            self.assertEqual(self.client.get(url("reproduccion:lista", self.empresa)).status_code, 403)
            self.assertEqual(self.crear(miembro.usuario).status_code, 403)

    def test_solo_hembras(self):
        self.assertEqual(self.crear(self.propietario.usuario, animal=self.toro.pk).status_code, 200)
        self.assertFalse(EventoReproductivo.objects.exists())

    def test_el_modelo_tambien_exige_hembra_y_toro_macho(self):
        with self.assertRaises(ValidationError):
            EventoReproductivo.objects.create(empresa=self.empresa, animal=self.toro, tipo="celo", fecha=self.hoy)
        with self.assertRaises(ValidationError):
            EventoReproductivo.objects.create(
                empresa=self.empresa, animal=self.vaca, tipo="monta", fecha=self.hoy, reproductor=self.vaca
            )

    def test_reglas_por_tipo(self):
        casos = {
            "monta sin toro": {"reproductor": ""},
            "inseminación sin semen ni toro": {"tipo": "inseminacion", "reproductor": ""},
            "diagnóstico sin resultado": {"tipo": "diagnostico", "reproductor": ""},
            "toro hembra": {"reproductor": self.vaca.pk},
        }
        for nombre, extra in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.crear(self.propietario.usuario, **extra).status_code, 200)
        self.assertFalse(EventoReproductivo.objects.exists())

    def test_los_campos_que_no_aplican_se_limpian(self):
        self.crear(self.propietario.usuario, tipo="celo", resultado="gestante", semen="X")
        evento = EventoReproductivo.objects.get()
        self.assertEqual((evento.reproductor, evento.resultado, evento.semen), (None, "", ""))

    def test_cria_debe_ser_hija_de_la_hembra(self):
        otra_vaca = hacer_animal(self.empresa, self.norte, "V-2", sexo="hembra")
        ternero = hacer_animal(self.empresa, self.norte, "C-1", madre=otra_vaca)
        self.assertEqual(self.crear(self.propietario.usuario, tipo="parto", reproductor="", cria=ternero.pk).status_code, 200)
        propio = hacer_animal(self.empresa, self.norte, "C-2", madre=self.vaca)
        self.assertEqual(self.crear(self.propietario.usuario, tipo="parto", reproductor="", cria=propio.pk).status_code, 302)

    def test_referencias_de_otra_empresa(self):
        otra, _ = hacer_empresa("Otra")
        finca = hacer_finca(otra)
        for campo, valor in (
            ("animal", hacer_animal(otra, finca, "AJ-V", sexo="hembra").pk),
            ("reproductor", hacer_animal(otra, finca, "AJ-T", sexo="macho").pk),
        ):
            with self.subTest(campo):
                self.assertEqual(self.crear(self.propietario.usuario, **{campo: valor}).status_code, 200)
        self.assertFalse(EventoReproductivo.objects.exists())

    def test_estado_respeta_el_alcance_y_la_empresa(self):
        sur = hacer_animal(self.empresa, self.sur, "V-SUR", sexo="hembra")
        otra, _ = hacer_empresa("Otra 2")
        hacer_animal(otra, hacer_finca(otra), "V-AJENA", sexo="hembra")
        EventoReproductivo.objects.create(empresa=self.empresa, animal=self.vaca, tipo="monta", fecha=self.hoy, reproductor=self.toro)
        filas = servicios.estados_de_hembras(self.mayordomo)
        self.assertEqual([h.numero_arete for h, _ in filas], ["V-1"])
        self.assertEqual(filas[0][1].codigo, "servida")
        todas = servicios.estados_de_hembras(self.propietario)
        self.assertEqual({h.numero_arete for h, _ in todas}, {"V-1", "V-SUR"})
        self.assertEqual([h.numero_arete for h, _ in servicios.estados_de_hembras(self.propietario, codigo="servida")], ["V-1"])
        self.client.force_login(self.mayordomo.usuario)
        pagina = self.client.get(url("reproduccion:estado", self.empresa))
        self.assertContains(pagina, ">V-1</a>")
        self.assertNotContains(pagina, "V-SUR")
        self.assertNotContains(pagina, "V-AJENA")

    def test_el_detalle_muestra_reproduccion_solo_en_hembras(self):
        self.client.force_login(self.propietario.usuario)
        self.assertContains(self.client.get(url("ganaderia:detalle", self.empresa, pk=self.vaca.pk)), "<h2>Reproducción</h2>")
        self.assertNotContains(self.client.get(url("ganaderia:detalle", self.empresa, pk=self.toro.pk)), "<h2>Reproducción</h2>")
