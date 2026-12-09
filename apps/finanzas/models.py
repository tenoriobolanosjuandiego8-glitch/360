from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.nucleo.consultas import ConsultaPorFinca
from apps.nucleo.models import ModeloDeEmpresa


class ConsultaDeTransacciones(ConsultaPorFinca):
    campo_finca = "finca"


class Transaccion(ModeloDeEmpresa):
    """Un ingreso o un gasto de la empresa, asociado o no a una finca."""

    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        GASTO = "gasto", "Gasto"

    class Categoria(models.TextChoices):
        VENTA_ANIMALES = "venta_animales", "Venta de animales"
        VENTA_LECHE = "venta_leche", "Venta de leche"
        OTROS_INGRESOS = "otros_ingresos", "Otros ingresos"
        COMPRA_ANIMALES = "compra_animales", "Compra de animales"
        ALIMENTACION = "alimentacion", "Alimentación"
        SANIDAD = "sanidad", "Sanidad y medicamentos"
        MANO_DE_OBRA = "mano_de_obra", "Mano de obra y nómina"
        MANTENIMIENTO = "mantenimiento", "Mantenimiento y reparaciones"
        SERVICIOS = "servicios", "Servicios y transporte"
        IMPUESTOS = "impuestos", "Impuestos y tasas"
        OTROS_GASTOS = "otros_gastos", "Otros gastos"

    CATEGORIAS_DE_INGRESO = ("venta_animales", "venta_leche", "otros_ingresos")

    tipo = models.CharField("tipo", max_length=10, choices=Tipo.choices)
    categoria = models.CharField("categoría", max_length=20, choices=Categoria.choices)
    fecha = models.DateField("fecha")
    monto = models.DecimalField(
        "monto (COP)", max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    descripcion = models.CharField("descripción", max_length=200)
    tercero = models.CharField("cliente o proveedor", max_length=150, blank=True)
    comprobante = models.CharField("número de factura o comprobante", max_length=60, blank=True)
    finca = models.ForeignKey(
        "fincas.Finca", on_delete=models.PROTECT, null=True, blank=True,
        related_name="transacciones", verbose_name="finca",
    )
    animal = models.ForeignKey(
        "ganaderia.Animal", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="transacciones", verbose_name="animal",
    )
    registrado_por = models.ForeignKey(
        "cuentas.Usuario", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name="+", verbose_name="registrado por",
    )

    objects = ConsultaDeTransacciones.as_manager()
    relaciones_de_empresa = ("finca", "animal")

    class Meta:
        verbose_name = "transacción"
        verbose_name_plural = "transacciones"
        ordering = ["-fecha", "-id"]
        indexes = [models.Index(fields=["empresa", "fecha"]), models.Index(fields=["empresa", "tipo", "categoria"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.descripcion} · {self.monto}"

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        es_de_ingreso = self.categoria in self.CATEGORIAS_DE_INGRESO
        if (self.tipo == self.Tipo.INGRESO) != es_de_ingreso:
            raise ValidationError("La categoría no corresponde al tipo de la transacción.")
