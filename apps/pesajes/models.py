from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.nucleo.consultas import ConsultaDeRegistros
from apps.nucleo.models import ModeloDeRegistroAnimal


class Pesaje(ModeloDeRegistroAnimal):
    peso_kg = models.DecimalField(
        "peso (kg)", max_digits=7, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.1")), MaxValueValidator(Decimal("2500"))],
    )

    objects = ConsultaDeRegistros.as_manager()

    class Meta:
        verbose_name = "pesaje"
        verbose_name_plural = "pesajes"
        ordering = ["-fecha", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["animal", "fecha"], name="un_pesaje_por_animal_y_dia",
                violation_error_message="Ese animal ya tiene un peso registrado en esa fecha. Edita el existente.",
            ),
        ]
        indexes = [models.Index(fields=["empresa", "fecha"])]

    def __str__(self):
        return f"{self.animal} · {self.peso_kg} kg · {self.fecha:%d/%m/%Y}"

    def resumen(self):
        return f"{self.peso_kg:.1f} kg"
