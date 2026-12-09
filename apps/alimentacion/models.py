from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.nucleo.consultas import ConsultaPorFinca
from apps.nucleo.models import ModeloDeEmpresa


class ConsultaDeAlimentaciones(ConsultaPorFinca):
    campo_finca = "finca"


class RegistroAlimentacion(ModeloDeEmpresa):
    """Alimento suministrado a una finca o a uno de sus lotes. Descuenta del inventario."""

    finca = models.ForeignKey("fincas.Finca", on_delete=models.PROTECT, related_name="alimentaciones", verbose_name="finca")
    lote = models.ForeignKey(
        "ganaderia.Lote", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="alimentaciones", verbose_name="lote",
    )
    producto = models.ForeignKey(
        "inventario.Producto", on_delete=models.PROTECT, related_name="alimentaciones", verbose_name="alimento",
    )
    fecha = models.DateField("fecha")
    cantidad = models.DecimalField(
        "cantidad", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    animales_atendidos = models.PositiveIntegerField(
        "animales alimentados", null=True, blank=True,
        help_text="Si lo dejas vacío, contamos los animales activos del lote (o de la finca).",
    )
    observaciones = models.CharField("observaciones", max_length=300, blank=True)
    movimiento = models.OneToOneField(
        "inventario.MovimientoInventario", on_delete=models.PROTECT, null=True, editable=False,
        related_name="alimentacion", verbose_name="movimiento de inventario",
    )
    anulado = models.BooleanField("anulado", default=False, editable=False)
    registrado_por = models.ForeignKey(
        "cuentas.Usuario", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name="+", verbose_name="registrado por",
    )

    objects = ConsultaDeAlimentaciones.as_manager()
    relaciones_de_empresa = ("finca", "lote", "producto", "movimiento")

    class Meta:
        verbose_name = "alimentación"
        verbose_name_plural = "alimentaciones"
        ordering = ["-fecha", "-id"]
        indexes = [models.Index(fields=["empresa", "fecha"])]

    def __str__(self):
        return f"{self.producto.nombre} · {self.cantidad} · {self.fecha:%d/%m/%Y}"

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        if self.producto.finca_id != self.finca_id:
            raise ValidationError("El alimento está guardado en otra finca.")
        if self.lote_id and self.lote.finca_id != self.finca_id:
            raise ValidationError("El lote pertenece a otra finca.")
        if self.producto.categoria != "alimento":
            raise ValidationError("El producto no es un alimento.")
