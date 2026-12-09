import os
from datetime import date, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria
from apps.empresas.roles import Rol
from apps.fincas.models import Finca
from apps.nucleo.utilidades_pruebas import (
    PruebaConArchivos,
    agregar_miembro,
    hacer_animal,
    hacer_empresa,
    hacer_finca,
    hacer_lote,
    hacer_raza,
    imagen_png,
)

from . import servicios
from .models import Animal, Lote, MovimientoAnimal, Raza


def url(nombre, empresa, **kwargs):
    return reverse(nombre, kwargs={"slug_empresa": empresa.slug, **kwargs})


def primero_de_mes_hace(meses):
    hoy = timezone.localdate()
    total = hoy.year * 12 + hoy.month - 1 - meses
    anio, mes = divmod(total, 12)
    return date(anio, mes + 1, 1)


def datos_animal(base_finca, **extra):
    datos = {
        "numero_arete": "A-100", "nombre": "Mariposa", "especie": "bovino", "sexo": "hembra",
        "finca": base_finca.pk, "procedencia": "Nació en la finca",
    }
    datos.update(extra)
    return datos


class EdadTests(TestCase):
    def setUp(self):
        self.empresa, _ = hacer_empresa("Edad")
        self.finca = hacer_finca(self.empresa)

    def test_sin_fecha_no_hay_edad(self):
        self.assertIsNone(hacer_animal(self.empresa, self.finca).edad)

    def test_edad_calculada(self):
        casos = {0: "Menos de 1 mes", 5: "5 meses", 12: "1 año", 14: "1 año y 2 meses", 27: "2 años y 3 meses"}
        for meses, esperado in casos.items():
            with self.subTest(meses=meses):
                animal = hacer_animal(self.empresa, self.finca, fecha_nacimiento=primero_de_mes_hace(meses))
                self.assertEqual(animal.edad, esperado)


class RegistroDeAnimalesTests(PruebaConArchivos):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Registro")
        self.finca = hacer_finca(self.empresa, "Finca Uno")
        self.admin = agregar_miembro(self.empresa, Rol.ADMINISTRADOR)

    def crear(self, **extra):
        return self.client.post(url("ganaderia:crear", self.empresa), datos_animal(self.finca, **extra))

    def test_crear_animal_deja_historial_y_auditoria(self):
        self.client.force_login(self.admin.usuario)
        respuesta = self.crear()
        animal = Animal.objects.get(numero_arete="A-100")
        self.assertRedirects(respuesta, url("ganaderia:detalle", self.empresa, pk=animal.pk))
        self.assertEqual(animal.empresa_id, self.empresa.id)
        ingreso = animal.movimientos.get()
        self.assertEqual(ingreso.tipo, MovimientoAnimal.Tipo.INGRESO)
        self.assertEqual(ingreso.finca_destino, self.finca)
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=self.empresa, accion="animal.creado").exists())

    def test_roles_sin_permiso_no_registran_animales(self):
        for rol in (Rol.VETERINARIO, Rol.TRABAJADOR, Rol.FINANCIERO):
            with self.subTest(rol=rol):
                miembro = agregar_miembro(self.empresa, rol, fincas=[self.finca])
                self.client.force_login(miembro.usuario)
                self.assertEqual(self.crear().status_code, 403)
        self.assertFalse(Animal.objects.exists())

    def test_mayordomo_registra_en_su_finca_pero_no_en_otra(self):
        otra = hacer_finca(self.empresa, "Finca Dos")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.finca])
        self.client.force_login(mayordomo.usuario)
        self.assertEqual(self.crear().status_code, 302)
        respuesta = self.client.post(
            url("ganaderia:crear", self.empresa), datos_animal(otra, numero_arete="B-200")
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Animal.objects.filter(numero_arete="B-200").exists())

    def test_arete_repetido_se_rechaza_sin_distinguir_mayusculas_pero_no_entre_empresas(self):
        hacer_animal(self.empresa, self.finca, "A-100")
        self.client.force_login(self.admin.usuario)
        self.assertEqual(self.crear(numero_arete="a-100").status_code, 200)
        self.assertEqual(Animal.objects.filter(empresa=self.empresa).count(), 1)

        otra, propietario_ajeno = hacer_empresa("Otra")
        finca_ajena = hacer_finca(otra)
        self.client.force_login(propietario_ajeno.usuario)
        respuesta = self.client.post(url("ganaderia:crear", otra), datos_animal(finca_ajena))
        self.assertEqual(respuesta.status_code, 302)

    def test_referencias_de_otra_empresa_se_rechazan(self):
        otra, _ = hacer_empresa("Otra 2")
        finca_ajena = hacer_finca(otra)
        raza_ajena = hacer_raza(otra)
        madre_ajena = hacer_animal(otra, finca_ajena, "M-AJENA")
        lote_ajeno = hacer_lote(otra, finca_ajena)
        self.client.force_login(self.admin.usuario)
        for campo, valor in (
            ("finca", finca_ajena.pk), ("raza", raza_ajena.pk), ("madre", madre_ajena.pk), ("lote", lote_ajeno.pk),
        ):
            with self.subTest(campo=campo):
                self.assertEqual(self.crear(**{campo: valor}).status_code, 200)
        self.assertFalse(Animal.objects.filter(numero_arete="A-100").exists())

    def test_reglas_de_coherencia_del_formulario(self):
        self.client.force_login(self.admin.usuario)
        otra_finca = hacer_finca(self.empresa, "Finca Dos")
        lote_de_otra_finca = hacer_lote(self.empresa, otra_finca)
        raza_ovina = hacer_raza(self.empresa, "Pelibuey", especie="ovino")
        macho = hacer_animal(self.empresa, self.finca, "TORO-1", sexo="macho")
        hembra = hacer_animal(self.empresa, self.finca, "VACA-1", sexo="hembra")
        casos = {
            "lote de otra finca": {"lote": lote_de_otra_finca.pk},
            "raza de otra especie": {"raza": raza_ovina.pk},
            "madre macho": {"madre": macho.pk},
            "padre hembra": {"padre": hembra.pk},
            "nacimiento futuro": {"fecha_nacimiento": (timezone.localdate() + timedelta(days=3)).isoformat()},
        }
        for nombre, extra in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.crear(**extra).status_code, 200)
        self.assertFalse(Animal.objects.filter(numero_arete="A-100").exists())

    def test_padres_validos_se_guardan(self):
        self.client.force_login(self.admin.usuario)
        madre = hacer_animal(self.empresa, self.finca, "VACA-2", sexo="hembra")
        padre = hacer_animal(self.empresa, self.finca, "TORO-2", sexo="macho")
        self.crear(madre=madre.pk, padre=padre.pk)
        animal = Animal.objects.get(numero_arete="A-100")
        self.assertEqual((animal.madre, animal.padre), (madre, padre))

    def test_post_no_puede_inyectar_otra_empresa(self):
        otra, _ = hacer_empresa("Otra 3")
        self.client.force_login(self.admin.usuario)
        self.crear(empresa=otra.pk, empresa_id=otra.pk)
        self.assertEqual(Animal.objects.get(numero_arete="A-100").empresa_id, self.empresa.id)

    def test_editar_no_cambia_la_finca_aunque_el_post_lo_intente(self):
        otra = hacer_finca(self.empresa, "Finca Dos")
        animal = hacer_animal(self.empresa, self.finca, "E-1")
        self.client.force_login(self.admin.usuario)
        datos = datos_animal(otra, numero_arete="E-1", nombre="Renombrada")
        respuesta = self.client.post(url("ganaderia:editar", self.empresa, pk=animal.pk), datos)
        self.assertEqual(respuesta.status_code, 302)
        animal.refresh_from_db()
        self.assertEqual((animal.nombre, animal.finca), ("Renombrada", self.finca))
        self.assertTrue(RegistroAuditoria.objects.filter(empresa=self.empresa, accion="animal.actualizado").exists())

    def test_no_se_edita_un_animal_de_otra_empresa(self):
        otra, propietario_ajeno = hacer_empresa("Otra 4")
        finca_ajena = hacer_finca(otra)
        ajeno = hacer_animal(otra, finca_ajena, "AJ-1")
        self.client.force_login(self.admin.usuario)
        respuesta = self.client.post(
            url("ganaderia:editar", self.empresa, pk=ajeno.pk), datos_animal(self.finca, numero_arete="AJ-1", nombre="X")
        )
        self.assertEqual(respuesta.status_code, 404)
        ajeno.refresh_from_db()
        self.assertEqual(ajeno.nombre, "")


class ListadoYExportacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.empresa, cls.propietario = hacer_empresa("Listado")
        cls.finca1 = hacer_finca(cls.empresa, "Norte")
        cls.finca2 = hacer_finca(cls.empresa, "Sur")
        cls.holstein = hacer_raza(cls.empresa, "Holstein")
        cls.adulta = hacer_animal(
            cls.empresa, cls.finca1, "ADU-1", sexo="hembra", raza=cls.holstein,
            fecha_nacimiento=primero_de_mes_hace(36), nombre="Reina",
        )
        cls.ternero = hacer_animal(
            cls.empresa, cls.finca2, "TER-1", sexo="macho", fecha_nacimiento=primero_de_mes_hace(0), nombre="=1+1",
        )
        cls.vendido = hacer_animal(cls.empresa, cls.finca1, "VEN-1", estado="vendido")
        cls.otra, cls.propietario_ajeno = hacer_empresa("Otra Listado")
        cls.animal_ajeno = hacer_animal(cls.otra, hacer_finca(cls.otra), "AJENO-1")

    def listar(self, **filtros):
        self.client.force_login(self.propietario.usuario)
        return self.client.get(url("ganaderia:lista", self.empresa), filtros)

    def test_filtros(self):
        casos = [
            ({"finca": self.finca1.pk}, ["ADU-1", "VEN-1"], ["TER-1"]),
            ({"sexo": "macho"}, ["TER-1"], ["ADU-1"]),
            ({"estado": "vendido"}, ["VEN-1"], ["ADU-1", "TER-1"]),
            ({"raza": self.holstein.pk}, ["ADU-1"], ["TER-1", "VEN-1"]),
            ({"q": "reina"}, ["ADU-1"], ["TER-1"]),
            ({"edad": "2_4"}, ["ADU-1"], ["TER-1"]),
            ({"edad": "menos_1"}, ["TER-1"], ["ADU-1"]),
        ]
        for filtros, presentes, ausentes in casos:
            with self.subTest(filtros=filtros):
                respuesta = self.listar(**filtros)
                for arete in presentes:
                    self.assertContains(respuesta, f">{arete}</a>")
                for arete in ausentes:
                    self.assertNotContains(respuesta, f">{arete}</a>")

    def test_nunca_aparece_un_animal_de_otra_empresa(self):
        self.assertNotContains(self.listar(), ">AJENO-1</a>")
        self.assertNotContains(self.listar(q="AJENO"), ">AJENO-1</a>")

    def test_filtrar_por_finca_ajena_no_trae_nada(self):
        otra_finca = Finca.objects.get(empresa=self.otra)
        respuesta = self.listar(finca=otra_finca.pk)  # valor inválido para esta empresa: se ignora
        self.assertNotContains(respuesta, ">AJENO-1</a>")

    def test_exportar_csv_respeta_filtros_empresa_y_neutraliza_formulas(self):
        self.client.force_login(self.propietario.usuario)
        respuesta = self.client.get(url("ganaderia:exportar", self.empresa), {"sexo": "macho"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("text/csv", respuesta["Content-Type"])
        contenido = respuesta.content.decode("utf-8-sig")
        self.assertIn("TER-1", contenido)
        self.assertNotIn("ADU-1", contenido)
        self.assertNotIn("AJENO-1", contenido)
        self.assertIn("'=1+1", contenido)
        self.assertNotIn(",=1+1", contenido)

    def test_exportar_csv_de_un_mayordomo_solo_trae_sus_fincas(self):
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.finca2])
        self.client.force_login(mayordomo.usuario)
        contenido = self.client.get(url("ganaderia:exportar", self.empresa)).content.decode("utf-8-sig")
        self.assertIn("TER-1", contenido)
        self.assertNotIn("ADU-1", contenido)

    def test_exportar_exige_permiso_y_sesion(self):
        self.assertEqual(self.client.get(url("ganaderia:exportar", self.empresa)).status_code, 302)
        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.client.force_login(financiero.usuario)
        self.assertEqual(self.client.get(url("ganaderia:exportar", self.empresa)).status_code, 403)


class MovimientosTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Movimientos")
        self.norte = hacer_finca(self.empresa, "Norte")
        self.sur = hacer_finca(self.empresa, "Sur")
        self.lote = hacer_lote(self.empresa, self.norte, "Levante")
        self.animal = hacer_animal(self.empresa, self.norte, "MOV-1", lote=self.lote)
        self.hoy = timezone.localdate()

    def mover(self, tipo, **extra):
        self.client.force_login(self.propietario.usuario)
        datos = {"tipo": tipo, "fecha": self.hoy.isoformat(), "detalle": "prueba", **extra}
        return self.client.post(url("ganaderia:movimiento", self.empresa, pk=self.animal.pk), datos)

    def test_traslado_cambia_la_finca_limpia_el_lote_y_queda_en_el_historial(self):
        respuesta = self.mover("traslado", finca_destino=self.sur.pk)
        self.assertRedirects(respuesta, url("ganaderia:detalle", self.empresa, pk=self.animal.pk))
        self.animal.refresh_from_db()
        self.assertEqual(self.animal.finca, self.sur)
        self.assertIsNone(self.animal.lote)
        movimiento = self.animal.movimientos.first()
        self.assertEqual((movimiento.tipo, movimiento.finca_origen, movimiento.finca_destino), ("traslado", self.norte, self.sur))

    def test_venta_salida_y_muerte_cambian_el_estado(self):
        for tipo, estado in (("venta", "vendido"), ("salida", "inactivo"), ("muerte", "muerto")):
            with self.subTest(tipo=tipo):
                animal = hacer_animal(self.empresa, self.norte)
                self.client.force_login(self.propietario.usuario)
                self.client.post(url("ganaderia:movimiento", self.empresa, pk=animal.pk), {
                    "tipo": tipo, "fecha": self.hoy.isoformat(),
                })
                animal.refresh_from_db()
                self.assertEqual(animal.estado, estado)

    def test_un_animal_cerrado_no_se_vuelve_a_mover(self):
        self.mover("venta")
        self.animal.refresh_from_db()
        with self.assertRaises(ValidationError):
            servicios.registrar_movimiento(
                animal=self.animal, membresia=self.propietario, tipo="traslado", fecha=self.hoy, finca_destino=self.sur
            )

    def test_traslado_exige_destino_valido(self):
        self.assertEqual(self.mover("traslado").status_code, 200)  # sin destino
        self.assertEqual(self.mover("traslado", finca_destino=self.norte.pk).status_code, 200)  # misma finca
        otra, _ = hacer_empresa("Otra")
        self.assertEqual(self.mover("traslado", finca_destino=hacer_finca(otra).pk).status_code, 200)  # ajena
        self.animal.refresh_from_db()
        self.assertEqual(self.animal.finca, self.norte)

    def test_el_servicio_tambien_rechaza_un_destino_ajeno(self):
        otra, _ = hacer_empresa("Otra 2")
        with self.assertRaises(ValidationError):
            servicios.registrar_movimiento(
                animal=self.animal, membresia=self.propietario, tipo="traslado", fecha=self.hoy,
                finca_destino=hacer_finca(otra),
            )

    def test_fecha_futura_se_rechaza(self):
        respuesta = self.mover("venta", fecha=(self.hoy + timedelta(days=2)).isoformat())
        self.assertEqual(respuesta.status_code, 200)
        self.animal.refresh_from_db()
        self.assertEqual(self.animal.estado, "activo")

    def test_mayordomo_solo_traslada_hacia_sus_fincas(self):
        tercera = hacer_finca(self.empresa, "Oriente")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.norte, self.sur])
        self.client.force_login(mayordomo.usuario)
        ruta = url("ganaderia:movimiento", self.empresa, pk=self.animal.pk)
        datos = {"tipo": "traslado", "fecha": self.hoy.isoformat()}
        self.assertEqual(self.client.post(ruta, {**datos, "finca_destino": tercera.pk}).status_code, 200)
        self.assertEqual(self.client.post(ruta, {**datos, "finca_destino": self.sur.pk}).status_code, 302)

    def test_mayordomo_no_mueve_animales_de_fincas_ajenas(self):
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.sur])
        self.client.force_login(mayordomo.usuario)
        respuesta = self.client.post(
            url("ganaderia:movimiento", self.empresa, pk=self.animal.pk), {"tipo": "venta", "fecha": self.hoy.isoformat()}
        )
        self.assertEqual(respuesta.status_code, 404)
        with self.assertRaises(PermissionDenied):
            servicios.registrar_movimiento(
                animal=self.animal, membresia=mayordomo, tipo="venta", fecha=self.hoy
            )

    def test_trabajador_y_veterinario_no_registran_movimientos(self):
        for rol in (Rol.TRABAJADOR, Rol.VETERINARIO):
            miembro = agregar_miembro(self.empresa, rol, fincas=[self.norte])
            self.client.force_login(miembro.usuario)
            respuesta = self.client.post(
                url("ganaderia:movimiento", self.empresa, pk=self.animal.pk),
                {"tipo": "venta", "fecha": self.hoy.isoformat()},
            )
            self.assertEqual(respuesta.status_code, 403)

    def test_animal_de_otra_empresa_da_404(self):
        otra, propietario_ajeno = hacer_empresa("Otra 3")
        self.client.force_login(propietario_ajeno.usuario)
        respuesta = self.client.post(
            url("ganaderia:movimiento", otra, pk=self.animal.pk), {"tipo": "venta", "fecha": self.hoy.isoformat()}
        )
        self.assertEqual(respuesta.status_code, 404)
        self.animal.refresh_from_db()
        self.assertEqual(self.animal.estado, "activo")

    def test_el_detalle_muestra_el_historial(self):
        self.mover("traslado", finca_destino=self.sur.pk)
        respuesta = self.client.get(url("ganaderia:detalle", self.empresa, pk=self.animal.pk))
        self.assertContains(respuesta, "Traslado entre fincas")
        self.assertContains(respuesta, "Norte → Sur")


class RazasYLotesTests(TestCase):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Catálogos")
        self.finca = hacer_finca(self.empresa, "Norte")
        self.client.force_login(self.propietario.usuario)

    def test_crear_raza_y_rechazar_repetida(self):
        ruta = url("ganaderia:raza_crear", self.empresa)
        self.assertEqual(self.client.post(ruta, {"nombre": "Brahman", "especie": "bovino"}).status_code, 302)
        self.assertEqual(self.client.post(ruta, {"nombre": "brahman", "especie": "bovino"}).status_code, 200)
        self.assertEqual(self.client.post(ruta, {"nombre": "Brahman", "especie": "ovino"}).status_code, 302)
        self.assertEqual(Raza.objects.filter(empresa=self.empresa).count(), 2)

    def test_las_razas_son_de_cada_empresa(self):
        otra, propietario_ajeno = hacer_empresa("Otra")
        hacer_raza(otra, "Gyr")
        self.assertNotContains(self.client.get(url("ganaderia:razas", self.empresa)), "Gyr")
        raza_ajena = Raza.objects.get(empresa=otra)
        self.assertEqual(self.client.get(url("ganaderia:raza_editar", self.empresa, pk=raza_ajena.pk)).status_code, 404)

    def test_la_especie_de_una_raza_no_se_cambia(self):
        raza = hacer_raza(self.empresa, "Normando")
        self.client.post(url("ganaderia:raza_editar", self.empresa, pk=raza.pk), {
            "nombre": "Normando", "especie": "ovino", "descripcion": "ajustada",
        })
        raza.refresh_from_db()
        self.assertEqual((raza.especie, raza.descripcion), ("bovino", "ajustada"))

    def test_crear_lote_y_rechazar_repetido_en_la_misma_finca(self):
        ruta = url("ganaderia:lote_crear", self.empresa)
        datos = {"finca": self.finca.pk, "nombre": "Levante", "activo": "on"}
        self.assertEqual(self.client.post(ruta, datos).status_code, 302)
        self.assertEqual(self.client.post(ruta, {**datos, "nombre": "levante"}).status_code, 200)
        otra_finca = hacer_finca(self.empresa, "Sur")
        self.assertEqual(self.client.post(ruta, {**datos, "finca": otra_finca.pk}).status_code, 302)

    def test_lote_en_finca_de_otra_empresa_se_rechaza(self):
        otra, _ = hacer_empresa("Otra 2")
        respuesta = self.client.post(
            url("ganaderia:lote_crear", self.empresa), {"finca": hacer_finca(otra).pk, "nombre": "Robado", "activo": "on"}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Lote.objects.filter(nombre="Robado").exists())

    def test_mayordomo_solo_crea_lotes_en_sus_fincas(self):
        otra_finca = hacer_finca(self.empresa, "Sur")
        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[self.finca])
        self.client.force_login(mayordomo.usuario)
        ruta = url("ganaderia:lote_crear", self.empresa)
        self.assertEqual(self.client.post(ruta, {"finca": otra_finca.pk, "nombre": "L1", "activo": "on"}).status_code, 200)
        self.assertEqual(self.client.post(ruta, {"finca": self.finca.pk, "nombre": "L1", "activo": "on"}).status_code, 302)

    def test_trabajador_ve_pero_no_crea(self):
        trabajador = agregar_miembro(self.empresa, Rol.TRABAJADOR, fincas=[self.finca])
        self.client.force_login(trabajador.usuario)
        self.assertEqual(self.client.get(url("ganaderia:razas", self.empresa)).status_code, 200)
        self.assertEqual(self.client.get(url("ganaderia:raza_crear", self.empresa)).status_code, 403)
        self.assertEqual(self.client.get(url("ganaderia:lote_crear", self.empresa)).status_code, 403)


class ImagenesTests(PruebaConArchivos):
    def setUp(self):
        self.empresa, self.propietario = hacer_empresa("Imágenes")
        self.finca = hacer_finca(self.empresa, "Norte")
        self.client.force_login(self.propietario.usuario)

    def subir_animal(self, archivo, arete="IMG-1"):
        return self.client.post(
            url("ganaderia:crear", self.empresa), datos_animal(self.finca, numero_arete=arete, foto=archivo)
        )

    def test_la_foto_se_guarda_en_la_carpeta_privada_de_la_empresa_con_nombre_aleatorio(self):
        self.assertEqual(self.subir_animal(imagen_png("mi foto personal.png")).status_code, 302)
        animal = Animal.objects.get(numero_arete="IMG-1")
        self.assertTrue(animal.foto.name.startswith(f"privado/empresa_{self.empresa.id}/animales/"))
        self.assertNotIn("personal", animal.foto.name)
        self.assertTrue(os.path.exists(animal.foto.path))

    def test_la_foto_solo_se_entrega_a_quien_tiene_acceso(self):
        self.subir_animal(imagen_png())
        animal = Animal.objects.get(numero_arete="IMG-1")
        ruta = url("ganaderia:foto", self.empresa, pk=animal.pk)

        respuesta = self.client.get(ruta)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta["Content-Type"], "image/png")
        self.assertIn("private", respuesta["Cache-Control"])
        respuesta.close()

        otra, propietario_ajeno = hacer_empresa("Otra")
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.get(ruta).status_code, 404)  # no es miembro
        self.assertEqual(self.client.get(url("ganaderia:foto", otra, pk=animal.pk)).status_code, 404)  # id ajeno

        mayordomo = agregar_miembro(self.empresa, Rol.MAYORDOMO, fincas=[hacer_finca(self.empresa, "Sur")])
        self.client.force_login(mayordomo.usuario)
        self.assertEqual(self.client.get(ruta).status_code, 404)  # finca no asignada

        financiero = agregar_miembro(self.empresa, Rol.FINANCIERO)
        self.client.force_login(financiero.usuario)
        self.assertEqual(self.client.get(ruta).status_code, 403)  # sin permiso sobre animales

        self.client.logout()
        self.assertEqual(self.client.get(ruta).status_code, 302)  # sin sesión

    def test_los_archivos_no_estan_publicados_por_url(self):
        self.subir_animal(imagen_png())
        animal = Animal.objects.get(numero_arete="IMG-1")
        self.assertEqual(self.client.get(f"/media/{animal.foto.name}").status_code, 404)

    def test_animal_sin_foto_da_404(self):
        animal = hacer_animal(self.empresa, self.finca, "SIN-FOTO")
        self.assertEqual(self.client.get(url("ganaderia:foto", self.empresa, pk=animal.pk)).status_code, 404)

    def test_archivos_que_no_son_imagen_se_rechazan(self):
        casos = {
            "texto disfrazado": SimpleUploadedFile("falsa.png", b"esto no es una imagen", content_type="image/png"),
            "script": SimpleUploadedFile("x.html", b"<script>alert(1)</script>", content_type="text/html"),
            "svg": SimpleUploadedFile("x.svg", b"<svg onload='alert(1)'></svg>", content_type="image/svg+xml"),
            "gif": SimpleUploadedFile("x.gif", imagen_png().read(), content_type="image/gif"),
        }
        for nombre, archivo in casos.items():
            with self.subTest(nombre):
                self.assertEqual(self.subir_animal(archivo, arete=f"MAL-{nombre[:3]}").status_code, 200)
        self.assertFalse(Animal.objects.exists())

    def test_imagen_demasiado_pesada_se_rechaza(self):
        base = imagen_png().read()
        pesada = SimpleUploadedFile("pesada.png", base + b"0" * (4 * 1024 * 1024), content_type="image/png")
        self.assertEqual(self.subir_animal(pesada, arete="PESADA").status_code, 200)
        self.assertFalse(Animal.objects.filter(numero_arete="PESADA").exists())

    def test_reemplazar_y_quitar_la_foto_borra_el_archivo_anterior(self):
        self.subir_animal(imagen_png())
        animal = Animal.objects.get(numero_arete="IMG-1")
        primera = animal.foto.path
        ruta = url("ganaderia:editar", self.empresa, pk=animal.pk)

        self.client.post(ruta, datos_animal(self.finca, numero_arete="IMG-1", foto=imagen_png("otra.png")))
        animal.refresh_from_db()
        self.assertFalse(os.path.exists(primera))
        segunda = animal.foto.path
        self.assertTrue(os.path.exists(segunda))

        self.client.post(ruta, datos_animal(self.finca, numero_arete="IMG-1", quitar_foto="on"))
        animal.refresh_from_db()
        self.assertFalse(animal.foto)
        self.assertFalse(os.path.exists(segunda))

    def test_editar_sin_subir_nada_conserva_la_foto(self):
        self.subir_animal(imagen_png())
        animal = Animal.objects.get(numero_arete="IMG-1")
        self.client.post(
            url("ganaderia:editar", self.empresa, pk=animal.pk), datos_animal(self.finca, numero_arete="IMG-1", nombre="Nueva")
        )
        animal.refresh_from_db()
        self.assertTrue(animal.foto)
        self.assertEqual(animal.nombre, "Nueva")

    def test_foto_de_finca_y_logo_de_empresa(self):
        datos_finca = {"nombre": "Con foto", "estado": "activa", "foto": imagen_png()}
        self.client.post(url("fincas:crear", self.empresa), datos_finca)
        finca = Finca.objects.get(nombre="Con foto")
        self.assertTrue(finca.foto.name.startswith(f"privado/empresa_{self.empresa.id}/fincas/"))
        respuesta = self.client.get(url("fincas:foto", self.empresa, pk=finca.pk))
        self.assertEqual(respuesta.status_code, 200)
        respuesta.close()

        datos_empresa = {
            "nombre": "Imágenes", "razon_social": "", "nit": "", "descripcion": "", "telefono": "", "correo": "",
            "direccion": "", "departamento": "", "municipio": "", "logo": imagen_png("logo.png"),
        }
        self.client.post(url("empresas:configuracion", self.empresa), datos_empresa)
        self.empresa.refresh_from_db()
        self.assertTrue(self.empresa.logo.name.startswith(f"privado/empresa_{self.empresa.id}/logo/"))
        respuesta = self.client.get(url("empresas:logo", self.empresa))
        self.assertEqual(respuesta.status_code, 200)
        respuesta.close()

        otra, propietario_ajeno = hacer_empresa("Otra 5")
        self.client.force_login(propietario_ajeno.usuario)
        self.assertEqual(self.client.get(url("empresas:logo", self.empresa)).status_code, 404)
        self.assertEqual(self.client.get(url("fincas:foto", otra, pk=finca.pk)).status_code, 404)
