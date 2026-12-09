import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.nucleo.utilidades_pruebas import CLAVE, hacer_usuario

Usuario = get_user_model()


class RegistroTests(TestCase):
    datos = {
        "nombres": "Ana", "apellidos": "Pérez", "correo": "Ana@Ejemplo.test", "telefono": "3001234567",
        "password1": CLAVE, "password2": CLAVE,
    }

    def test_registro_crea_usuario_inicia_sesion_y_va_a_comenzar(self):
        respuesta = self.client.post(reverse("cuentas:registro"), self.datos)
        self.assertRedirects(respuesta, reverse("empresas:comenzar"))
        usuario = Usuario.objects.get(correo="ana@ejemplo.test")
        self.assertEqual(usuario.nombre_completo, "Ana Pérez")
        self.assertNotEqual(usuario.password, CLAVE)  # se guarda con hash
        self.assertEqual(int(self.client.session["_auth_user_id"]), usuario.pk)

    def test_registro_con_invitacion_vuelve_al_enlace(self):
        destino = reverse("empresas:invitacion_enlace", kwargs={"token": "abc"})
        respuesta = self.client.post(reverse("cuentas:registro"), {**self.datos, "next": destino})
        self.assertRedirects(respuesta, destino, fetch_redirect_response=False)

    def test_registro_ignora_destinos_externos(self):
        respuesta = self.client.post(reverse("cuentas:registro"), {**self.datos, "next": "https://malo.example/"})
        self.assertRedirects(respuesta, reverse("empresas:comenzar"))

    def test_correo_repetido_se_rechaza_sin_distinguir_mayusculas(self):
        hacer_usuario("ana@ejemplo.test")
        respuesta = self.client.post(reverse("cuentas:registro"), self.datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Usuario.objects.filter(correo__iexact="ana@ejemplo.test").count(), 1)

    def test_claves_distintas_o_debiles_se_rechazan(self):
        for clave1, clave2 in ((CLAVE, "otra-distinta-123"), ("12345678", "12345678"), ("corta", "corta")):
            with self.subTest(clave=clave1):
                respuesta = self.client.post(
                    reverse("cuentas:registro"), {**self.datos, "password1": clave1, "password2": clave2}
                )
                self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.exists())

    def test_telefono_es_opcional(self):
        respuesta = self.client.post(reverse("cuentas:registro"), {**self.datos, "telefono": ""})
        self.assertEqual(respuesta.status_code, 302)


class IngresoTests(TestCase):
    def setUp(self):
        self.usuario = hacer_usuario("campo@ejemplo.test")

    def test_ingreso_con_correo_sin_distinguir_mayusculas(self):
        respuesta = self.client.post(
            reverse("cuentas:ingresar"), {"username": "CAMPO@Ejemplo.test", "password": CLAVE}
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.usuario.pk)

    def test_clave_incorrecta_no_ingresa(self):
        respuesta = self.client.post(reverse("cuentas:ingresar"), {"username": "campo@ejemplo.test", "password": "mala"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_usuario_inactivo_no_ingresa(self):
        self.usuario.esta_activo = False
        self.usuario.save()
        respuesta = self.client.post(
            reverse("cuentas:ingresar"), {"username": "campo@ejemplo.test", "password": CLAVE}
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_cerrar_sesion_exige_post(self):
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.get(reverse("cuentas:salir")).status_code, 405)
        self.client.post(reverse("cuentas:salir"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_la_raiz_redirige_segun_la_sesion(self):
        self.assertRedirects(self.client.get("/"), reverse("cuentas:ingresar"))
        self.client.force_login(self.usuario)
        self.assertRedirects(self.client.get("/"), reverse("empresas:seleccionar"), fetch_redirect_response=False)

    def test_el_superusuario_se_crea_con_el_comando_estandar(self):
        admin = Usuario.objects.create_superuser("root@ejemplo.test", CLAVE, nombres="Ro", apellidos="Ot")
        self.assertTrue(admin.is_superuser and admin.is_staff and admin.is_active)


class RecuperarClaveTests(TestCase):
    def setUp(self):
        self.usuario = hacer_usuario("olvido@ejemplo.test")

    def test_flujo_completo_de_recuperacion(self):
        respuesta = self.client.post(reverse("cuentas:recuperar_clave"), {"email": "OLVIDO@ejemplo.test"})
        self.assertRedirects(respuesta, reverse("cuentas:recuperar_clave_enviada"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["olvido@ejemplo.test"])

        enlace = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
        respuesta = self.client.get(enlace, follow=True)
        url_formulario = respuesta.redirect_chain[-1][0]
        nueva = "Otra-clave-segura-456!"
        final = self.client.post(url_formulario, {"new_password1": nueva, "new_password2": nueva})
        self.assertRedirects(final, reverse("cuentas:restablecer_clave_completa"))

        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(nueva))

    def test_correo_inexistente_responde_igual_y_no_envia_nada(self):
        respuesta = self.client.post(reverse("cuentas:recuperar_clave"), {"email": "nadie@ejemplo.test"})
        self.assertRedirects(respuesta, reverse("cuentas:recuperar_clave_enviada"))
        self.assertEqual(len(mail.outbox), 0)

    def test_usuario_inactivo_no_recibe_correo(self):
        self.usuario.esta_activo = False
        self.usuario.save()
        self.client.post(reverse("cuentas:recuperar_clave"), {"email": "olvido@ejemplo.test"})
        self.assertEqual(len(mail.outbox), 0)

    def test_enlace_invalido_muestra_mensaje_de_enlace_vencido(self):
        respuesta = self.client.get(reverse("cuentas:restablecer_clave", kwargs={"uidb64": "xx", "token": "yy"}))
        self.assertContains(respuesta, "ya no sirve")


class PerfilTests(TestCase):
    def setUp(self):
        self.usuario = hacer_usuario("perfil@ejemplo.test", nombres="Luis")

    def test_perfil_exige_sesion(self):
        self.assertEqual(self.client.get(reverse("cuentas:perfil")).status_code, 302)

    def test_actualizar_perfil_no_cambia_el_correo(self):
        self.client.force_login(self.usuario)
        self.client.post(reverse("cuentas:perfil"), {
            "nombres": "Luis Carlos", "apellidos": "Mora", "telefono": "3100000000", "correo": "otro@ejemplo.test",
        })
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.nombres, "Luis Carlos")
        self.assertEqual(self.usuario.correo, "perfil@ejemplo.test")

    def test_cambiar_clave_mantiene_la_sesion(self):
        self.client.force_login(self.usuario)
        nueva = "Clave-nueva-segura-789!"
        respuesta = self.client.post(reverse("cuentas:cambiar_clave"), {
            "old_password": CLAVE, "new_password1": nueva, "new_password2": nueva,
        })
        self.assertRedirects(respuesta, reverse("cuentas:perfil"))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(nueva))
        self.assertEqual(self.client.get(reverse("cuentas:perfil")).status_code, 200)
