from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.nucleo.consultas import ConsultaDeRegistros
from apps.nucleo.models import ModeloDeRegistroAnimal


class ProduccionLeche(ModeloDeRegistroAnimal):
    """Litros que dio una vaca en un ordeño."""

    class Jornada(models.TextChoices):
        MANANA = "manana", "Mañana"
        TARDE = "tarde", "Tarde"

    jornada = models.CharField("ordeño", max_length=6, choices=Jornada.choices, default=Jornada.MANANA)
    litros = models.DecimalField(
        "litros", max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(Decimal("150"))],
    )

    objects = ConsultaDeRegistros.as_manager()

    class Meta:
        verbose_name = "producción de leche"
        verbose_name_plural = "producción de leche"
        ordering = ["-fecha", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["animal", "fecha", "jornada"], name="un_ordeno_por_animal_dia_y_jornada",
                violation_error_message="Ese animal ya tiene registrado ese ordeño. Edita el existente.",
            ),
        ]
        indexes = [models.Index(fields=["empresa", "fecha"])]

    def __str__(self):
        return f"{self.animal} · {self.litros} L · {self.fecha:%d/%m/%Y}"

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        if self.animal.sexo != "hembra":
            raise ValidationError("Solo las hembras producen leche.")

    def resumen(self):
        return f"{self.get_jornada_display()} · {self.litros:.1f} L"
