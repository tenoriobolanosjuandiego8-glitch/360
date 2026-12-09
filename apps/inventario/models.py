from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from apps.nucleo.consultas import ConsultaPorFinca
from apps.nucleo.models import ModeloDeEmpresa


class ConsultaDeProductos(ConsultaPorFinca):
    campo_finca = "finca"


class ConsultaDeMovimientos(ConsultaPorFinca):
    campo_finca = "producto__finca"


class Producto(ModeloDeEmpresa):
    """Un producto guardado en una finca (alimento, medicamento, insumo...).

    La existencia (``cantidad_actual``) solo cambia mediante movimientos de inventario,
    nunca se edita a mano.
    """

    class Categoria(models.TextChoices):
        ALIMENTO = "alimento", "Alimento"
        MEDICAMENTO = "medicamento", "Medicamento o vacuna"
        INSUMO = "insumo", "Insumo"
        HERRAMIENTA = "herramienta", "Herramienta o equipo"
        OTRO = "otro", "Otro"

    class Unidad(models.TextChoices):
        KILO = "kg", "Kilos"
        BULTO = "bulto", "Bultos"
        LITRO = "litro", "Litros"
        DOSIS = "dosis", "Dosis"
        UNIDAD = "unidad", "Unidades"

    finca = models.ForeignKey("fincas.Finca", on_delete=models.PROTECT, related_name="productos", verbose_name="finca")
    nombre = models.CharField("nombre", max_length=120)
    categoria = models.CharField("categoría", max_length=12, choices=Categoria.choices, default=Categoria.ALIMENTO)
    unidad = models.CharField("unidad", max_length=8, choices=Unidad.choices, default=Unidad.KILO)
    stock_minimo = models.DecimalField(
        "avisar cuando quede", max_digits=12, decimal_places=2, default=0,
        validators=[MinValueValidator(Decimal("0"))], help_text="Con esta cantidad o menos, el producto se marca como bajo.",
    )
    cantidad_actual = models.DecimalField("existencia", max_digits=12, decimal_places=2, default=0, editable=False)
    activo = models.BooleanField("activo", default=True)
    notas = models.CharField("notas", max_length=200, blank=True)

    objects = ConsultaDeProductos.as_manager()
    relaciones_de_empresa = ("finca",)

    class Meta:
        verbose_name = "producto"
        verbose_name_plural = "productos"
        ordering = ["finca__nombre", "nombre"]
        constraints = [
            models.UniqueConstraint(Lower("nombre"), "finca", name="producto_unico_por_finca"),
            models.CheckConstraint(condition=models.Q(cantidad_actual__gte=0), name="existencia_no_negativa"),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.finca})"

    @property
    def bajo_minimo(self):
        return self.activo and self.stock_minimo > 0 and self.cantidad_actual <= self.stock_minimo


class MovimientoInventario(ModeloDeEmpresa):
    """Entrada, salida o ajuste de existencia. No se edita: un error se corrige con otro movimiento."""

    class Tipo(models.TextChoices):
        ENTRADA = "entrada", "Entrada (compra o ingreso)"
        SALIDA = "salida", "Salida (uso o pérdida)"
        AJUSTE = "ajuste", "Ajuste por conteo"

    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="movimientos", verbose_name="producto")
    tipo = models.CharField("tipo", max_length=8, choices=Tipo.choices)
    cantidad = models.DecimalField(
        "cantidad", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0"))],
        help_text="En un ajuste es la cantidad contada.",
    )
    fecha = models.DateField("fecha")
    costo_unitario = models.DecimalField("costo por unidad", max_digits=12, decimal_places=2, null=True, blank=True)
    detalle = models.CharField("detalle", max_length=200, blank=True)
    saldo = models.DecimalField("existencia resultante", max_digits=12, decimal_places=2)
    registrado_por = models.ForeignKey(
        "cuentas.Usuario", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name="+", verbose_name="registrado por",
    )

    objects = ConsultaDeMovimientos.as_manager()
    relaciones_de_empresa = ("producto",)

    class Meta:
        verbose_name = "movimiento de inventario"
        verbose_name_plural = "movimientos de inventario"
        ordering = ["-fecha", "-id"]
        indexes = [models.Index(fields=["producto", "fecha"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.producto.nombre} · {self.cantidad}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Los movimientos de inventario no se editan; registra otro para corregir.")
        super().save(*args, **kwargs)
