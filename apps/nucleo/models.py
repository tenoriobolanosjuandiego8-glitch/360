from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ModeloConFechas(models.Model):
    creado_en = models.DateTimeField("creado", auto_now_add=True)
    actualizado_en = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        abstract = True


class ModeloDeEmpresa(ModeloConFechas):
    """Base de todo modelo que pertenece a una empresa.

    - ``empresa`` no es editable: ningún formulario puede recibirla desde la petición.
    - ``relaciones_de_empresa`` lista las relaciones que deben pertenecer a la MISMA
      empresa; se verifican en ``save()`` para impedir mezclar datos entre empresas,
      incluso desde la consola o código interno.
      (``bulk_create`` y ``update`` no pasan por ``save()``.)
    """

    empresa = models.ForeignKey(
        "empresas.Empresa",
        on_delete=models.PROTECT,
        editable=False,
        verbose_name="empresa",
    )

    relaciones_de_empresa: tuple = ()

    class Meta:
        abstract = True

    def verificar_consistencia_de_empresa(self):
        for nombre in self.relaciones_de_empresa:
            if getattr(self, f"{nombre}_id", None) is None:
                continue
            relacionado = getattr(self, nombre)
            if relacionado.empresa_id != self.empresa_id:
                raise ValidationError(f"La relación «{nombre}» pertenece a otra empresa.")

    def save(self, *args, **kwargs):
        self.verificar_consistencia_de_empresa()
        super().save(*args, **kwargs)


class ModeloDeRegistroAnimal(ModeloDeEmpresa):
    """Base de lo que se anota sobre un animal: sanidad, reproducción, pesajes...

    El alcance por finca se resuelve a través del animal (``animal__finca``), así que un
    mayordomo o un veterinario solo ve los registros de los animales de sus fincas.
    """

    animal = models.ForeignKey(
        "ganaderia.Animal", on_delete=models.PROTECT,
        related_name="%(app_label)s_%(class)s", verbose_name="animal",
    )
    fecha = models.DateField("fecha")
    observaciones = models.CharField("observaciones", max_length=300, blank=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        editable=False, related_name="+", verbose_name="registrado por",
    )

    relaciones_de_empresa = ("animal",)

    class Meta:
        abstract = True

    def resumen(self):
        """Texto corto para las tablas; cada registro lo define a su manera."""
        return ""
