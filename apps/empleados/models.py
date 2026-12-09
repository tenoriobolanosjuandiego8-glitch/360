from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from apps.nucleo.consultas import ConsultaPorFinca
from apps.nucleo.models import ModeloDeEmpresa


class ConsultaDeEmpleados(ConsultaPorFinca):
    campo_finca = "finca"


class Empleado(ModeloDeEmpresa):
    """Persona que trabaja en la empresa. No es lo mismo que un usuario: puede no tener cuenta."""

    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        RETIRADO = "retirado", "Retirado"

    nombres = models.CharField("nombres", max_length=100)
    apellidos = models.CharField("apellidos", max_length=100)
    documento = models.CharField("cédula", max_length=20, blank=True)
    cargo = models.CharField("cargo", max_length=100)
    finca = models.ForeignKey(
        "fincas.Finca", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="empleados", verbose_name="finca donde trabaja",
    )
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    fecha_ingreso = models.DateField("fecha de ingreso")
    fecha_retiro = models.DateField("fecha de retiro", null=True, blank=True)
    salario_mensual = models.DecimalField(
        "salario mensual (COP)", max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    estado = models.CharField("estado", max_length=10, choices=Estado.choices, default=Estado.ACTIVO)
    notas = models.CharField("notas", max_length=300, blank=True)

    objects = ConsultaDeEmpleados.as_manager()
    relaciones_de_empresa = ("finca",)

    class Meta:
        verbose_name = "empleado"
        verbose_name_plural = "empleados"
        ordering = ["apellidos", "nombres"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "documento"], condition=~Q(documento=""), name="documento_unico_por_empresa",
            ),
        ]

    def __str__(self):
        return self.nombre_completo

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}".strip()

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        if self.fecha_retiro and self.fecha_retiro < self.fecha_ingreso:
            raise ValidationError("La fecha de retiro no puede ser anterior a la de ingreso.")
        if self.estado == self.Estado.RETIRADO and not self.fecha_retiro:
            raise ValidationError("Un empleado retirado necesita fecha de retiro.")
