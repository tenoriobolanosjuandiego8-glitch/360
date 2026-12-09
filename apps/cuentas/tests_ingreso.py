from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.nucleo.utilidades_pruebas import CLAVE, hacer_usuario


class LimiteDeIngresoTests(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = hacer_usuario("limite@ejemplo.test")

    def intentar(self, clave):
        return self.client.post(reverse("cuentas:ingresar"), {"username": "limite@ejemplo.test", "password": clave})

    def test_bloquea_tras_cinco_fallos_incluso_con_la_clave_correcta(self):
        for _ in range(5):
            self.assertEqual(self.intentar("mala").status_code, 200)
        self.assertEqual(self.intentar(CLAVE).status_code, 429)

    def test_ingreso_correcto_reinicia_el_contador(self):
        for _ in range(3):
            self.intentar("mala")
        self.assertEqual(self.intentar(CLAVE).status_code, 302)
