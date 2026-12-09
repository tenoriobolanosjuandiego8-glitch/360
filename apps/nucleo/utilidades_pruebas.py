"""Utilidades para las pruebas (no es un módulo de pruebas)."""
import io
import shutil
import tempfile
from itertools import count

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from apps.empresas.models import Membresia
from apps.empresas.servicios import crear_empresa
from apps.fincas.models import AccesoFinca, Finca
from apps.ganaderia.models import Animal, Lote, Raza

CLAVE = "Clave-de-prueba-123!"
_secuencia = count(1)


def hacer_usuario(correo=None, **extra):
    n = next(_secuencia)
    nombres = extra.pop("nombres", "Nombre")
    apellidos = extra.pop("apellidos", f"Apellido{n}")
    return get_user_model().objects.create_user(
        correo=correo or f"usuario{n}@ejemplo.test",
        password=CLAVE,
        nombres=nombres,
        apellidos=apellidos,
        **extra,
    )


def hacer_empresa(nombre=None, propietario=None):
    """Crea una empresa y devuelve (empresa, membresía del propietario)."""
    n = next(_secuencia)
    propietario = propietario or hacer_usuario()
    empresa = crear_empresa(usuario=propietario, nombre=nombre or f"Ganadería {n}")
    return empresa, Membresia.objects.get(usuario=propietario, empresa=empresa)


def hacer_finca(empresa, nombre=None, **extra):
    n = next(_secuencia)
    return Finca.objects.create(empresa=empresa, nombre=nombre or f"Finca {n}", **extra)


def agregar_miembro(empresa, rol, fincas=(), usuario=None):
    usuario = usuario or hacer_usuario()
    membresia = Membresia.objects.create(usuario=usuario, empresa=empresa, rol=rol)
    for finca in fincas:
        AccesoFinca.objects.create(membresia=membresia, finca=finca)
    return membresia


def hacer_animal(empresa, finca, arete=None, **extra):
    n = next(_secuencia)
    return Animal.objects.create(
        empresa=empresa, finca=finca, numero_arete=arete or f"A{n:04d}", **extra
    )


def hacer_raza(empresa, nombre=None, especie="bovino"):
    n = next(_secuencia)
    return Raza.objects.create(empresa=empresa, nombre=nombre or f"Raza {n}", especie=especie)


def hacer_lote(empresa, finca, nombre=None):
    n = next(_secuencia)
    return Lote.objects.create(empresa=empresa, finca=finca, nombre=nombre or f"Lote {n}")


def imagen_png(nombre="foto.png", tamano=(20, 20)):
    """Una imagen PNG válida lista para subir en un formulario."""
    buffer = io.BytesIO()
    Image.new("RGB", tamano, (30, 120, 60)).save(buffer, format="PNG")
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/png")


class PruebaConArchivos(TestCase):
    """TestCase que guarda los archivos subidos en una carpeta temporal y la borra al terminar."""

    @classmethod
    def setUpClass(cls):
        cls._carpeta_media = tempfile.mkdtemp(prefix="ganadero360-pruebas-")
        cls._config_media = override_settings(MEDIA_ROOT=cls._carpeta_media)
        cls._config_media.enable()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls._config_media.disable()
        shutil.rmtree(cls._carpeta_media, ignore_errors=True)
