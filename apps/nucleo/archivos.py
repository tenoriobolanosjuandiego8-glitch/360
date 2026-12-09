"""Subida y entrega segura de imágenes.

- Los archivos se guardan fuera de cualquier ruta pública, en ``MEDIA_ROOT/privado/empresa_<id>/…``
  con un nombre aleatorio (nunca el que envía el usuario).
- ``MEDIA_URL`` NO se publica en ``config/urls.py``: la única forma de ver un archivo es una vista
  que comprueba la empresa y los permisos de quien lo pide.
"""
import mimetypes
import os
import uuid

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.http import FileResponse, Http404
from django.utils.deconstruct import deconstructible

TAMANO_MAXIMO_IMAGEN_MB = 3
EXTENSIONES_DE_IMAGEN = ["jpg", "jpeg", "png", "webp"]


@deconstructible
class RutaPrivada:
    """``upload_to`` que agrupa por empresa y descarta el nombre original."""

    def __init__(self, carpeta):
        self.carpeta = carpeta

    def __call__(self, instancia, nombre_original):
        extension = os.path.splitext(nombre_original)[1].lower()
        empresa_id = getattr(instancia, "empresa_id", None) or instancia.pk
        return f"privado/empresa_{empresa_id}/{self.carpeta}/{uuid.uuid4().hex}{extension}"


def validar_tamano_de_imagen(archivo):
    if archivo.size > TAMANO_MAXIMO_IMAGEN_MB * 1024 * 1024:
        raise ValidationError(f"La imagen no puede pesar más de {TAMANO_MAXIMO_IMAGEN_MB} MB.")


def validadores_de_imagen():
    # Que el contenido sea realmente una imagen lo comprueba Pillow (forms.ImageField).
    return [FileExtensionValidator(EXTENSIONES_DE_IMAGEN), validar_tamano_de_imagen]


def borrar_archivo(campo_de_archivo):
    if campo_de_archivo and campo_de_archivo.name:
        campo_de_archivo.storage.delete(campo_de_archivo.name)


def respuesta_de_imagen(campo_de_archivo):
    """Devuelve la imagen como descarga protegida o 404 si no existe."""
    if not campo_de_archivo or not campo_de_archivo.name:
        raise Http404("Sin imagen.")
    try:
        archivo = campo_de_archivo.storage.open(campo_de_archivo.name, "rb")
    except (FileNotFoundError, OSError):
        raise Http404("Sin imagen.")
    tipo, _ = mimetypes.guess_type(campo_de_archivo.name)
    respuesta = FileResponse(archivo, content_type=tipo or "application/octet-stream")
    respuesta["Cache-Control"] = "private, max-age=300"
    respuesta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return respuesta


class MixinArchivosReemplazables:
    """Para ModelForm con imágenes: añade «quitar» y borra del disco el archivo reemplazado.

    Usa un widget sin enlace al archivo actual, para no exponer su ruta.
    """

    campos_archivo = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._archivos_anteriores = {}
        for campo in self.campos_archivo:
            self.fields[campo].widget = forms.FileInput(
                attrs={"accept": "image/jpeg,image/png,image/webp"}
            )
            self.fields[campo].help_text = (
                f"JPG, PNG o WebP, hasta {TAMANO_MAXIMO_IMAGEN_MB} MB."
            )
            anterior = getattr(self.instance, campo).name if self.instance.pk else ""
            self._archivos_anteriores[campo] = anterior
            if anterior:
                self.fields[f"quitar_{campo}"] = forms.BooleanField(
                    required=False, label="Quitar la imagen actual"
                )

    def clean(self):
        datos = super().clean()
        for campo in self.campos_archivo:
            if datos.get(f"quitar_{campo}") and not self.files.get(campo):
                datos[campo] = False  # señal estándar de Django para vaciar el campo
        return datos

    def save(self, commit=True):
        instancia = super().save(commit=commit)
        if commit:
            for campo, anterior in self._archivos_anteriores.items():
                actual = getattr(instancia, campo).name
                if anterior and anterior != actual:
                    instancia._meta.get_field(campo).storage.delete(anterior)
        return instancia
