from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from apps.nucleo.archivos import RutaPrivada, validadores_de_imagen
from apps.nucleo.consultas import ConsultaDeEmpresa, ConsultaPorFinca
from apps.nucleo.models import ModeloDeEmpresa


class Especie(models.TextChoices):
    BOVINO = "bovino", "Bovino"
    BUFALINO = "bufalino", "Bufalino"
    OVINO = "ovino", "Ovino"
    CAPRINO = "caprino", "Caprino"
    EQUINO = "equino", "Equino"
    PORCINO = "porcino", "Porcino"


class Raza(ModeloDeEmpresa):
    """Raza definida por cada empresa (cada una maneja su propio catálogo)."""

    nombre = models.CharField("nombre", max_length=100)
    especie = models.CharField("especie", max_length=10, choices=Especie.choices, default=Especie.BOVINO)
    descripcion = models.CharField("descripción", max_length=200, blank=True)

    objects = ConsultaDeEmpresa.as_manager()

    class Meta:
        verbose_name = "raza"
        verbose_name_plural = "razas"
        ordering = ["especie", "nombre"]
        constraints = [
            models.UniqueConstraint(Lower("nombre"), "empresa", "especie", name="raza_unica_por_empresa_y_especie"),
        ]

    def __str__(self):
        return self.nombre


class ConsultaDeLotes(ConsultaPorFinca):
    campo_finca = "finca"


class Lote(ModeloDeEmpresa):
    """Grupo de animales dentro de una finca (por ejemplo «Novillas de levante»)."""

    finca = models.ForeignKey("fincas.Finca", on_delete=models.PROTECT, related_name="lotes", verbose_name="finca")
    nombre = models.CharField("nombre", max_length=100)
    descripcion = models.CharField("descripción", max_length=200, blank=True)
    activo = models.BooleanField("activo", default=True)

    objects = ConsultaDeLotes.as_manager()
    relaciones_de_empresa = ("finca",)

    class Meta:
        verbose_name = "lote"
        verbose_name_plural = "lotes"
        ordering = ["finca__nombre", "nombre"]
        constraints = [
            models.UniqueConstraint(Lower("nombre"), "finca", name="lote_unico_por_finca"),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.finca})"


class ConsultaDeAnimales(ConsultaPorFinca):
    campo_finca = "finca"


class Animal(ModeloDeEmpresa):
    class Sexo(models.TextChoices):
        HEMBRA = "hembra", "Hembra"
        MACHO = "macho", "Macho"

    class Estado(models.TextChoices):
        ACTIVO = "activo", "Activo"
        VENDIDO = "vendido", "Vendido"
        MUERTO = "muerto", "Muerto"
        INACTIVO = "inactivo", "Fuera de la empresa"

    finca = models.ForeignKey("fincas.Finca", on_delete=models.PROTECT, related_name="animales", verbose_name="finca")
    lote = models.ForeignKey(
        Lote, on_delete=models.SET_NULL, null=True, blank=True, related_name="animales", verbose_name="lote"
    )
    numero_arete = models.CharField("número de arete", max_length=40)
    nombre = models.CharField("nombre", max_length=100, blank=True)
    especie = models.CharField("especie", max_length=10, choices=Especie.choices, default=Especie.BOVINO)
    raza = models.ForeignKey(
        Raza, on_delete=models.SET_NULL, null=True, blank=True, related_name="animales", verbose_name="raza"
    )
    sexo = models.CharField("sexo", max_length=6, choices=Sexo.choices, default=Sexo.HEMBRA)
    fecha_nacimiento = models.DateField("fecha de nacimiento", null=True, blank=True)
    madre = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", verbose_name="madre"
    )
    padre = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", verbose_name="padre"
    )
    procedencia = models.CharField("procedencia", max_length=150, blank=True)
    estado = models.CharField("estado", max_length=12, choices=Estado.choices, default=Estado.ACTIVO)
    observaciones = models.TextField("observaciones", blank=True)
    foto = models.ImageField(
        "fotografía", upload_to=RutaPrivada("animales"), blank=True, validators=validadores_de_imagen()
    )

    objects = ConsultaDeAnimales.as_manager()
    relaciones_de_empresa = ("finca", "lote", "raza", "madre", "padre")

    class Meta:
        verbose_name = "animal"
        verbose_name_plural = "animales"
        ordering = ["numero_arete"]
        constraints = [
            models.UniqueConstraint(fields=["empresa", "numero_arete"], name="arete_unico_por_empresa"),
        ]
        indexes = [models.Index(fields=["empresa", "finca", "estado"])]

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        if self.pk and (self.madre_id == self.pk or self.padre_id == self.pk):
            raise ValidationError("Un animal no puede ser su propio padre o madre.")
        if self.lote_id and self.lote.finca_id != self.finca_id:
            raise ValidationError("El lote pertenece a otra finca.")
        if self.raza_id and self.raza.especie != self.especie:
            raise ValidationError("La raza no corresponde a la especie del animal.")
        if self.madre_id and self.madre.sexo != self.Sexo.HEMBRA:
            raise ValidationError("La madre debe ser una hembra.")
        if self.padre_id and self.padre.sexo != self.Sexo.MACHO:
            raise ValidationError("El padre debe ser un macho.")

    @property
    def edad_en_meses(self):
        if not self.fecha_nacimiento:
            return None
        hoy = timezone.localdate()
        nacimiento = self.fecha_nacimiento
        meses = (hoy.year - nacimiento.year) * 12 + hoy.month - nacimiento.month
        if hoy.day < nacimiento.day:
            meses -= 1
        return max(meses, 0)

    @property
    def edad(self):
        """Edad calculada a partir de la fecha de nacimiento, lista para mostrar."""
        meses = self.edad_en_meses
        if meses is None:
            return None
        anios, resto = divmod(meses, 12)
        partes = []
        if anios:
            partes.append(f"{anios} año" if anios == 1 else f"{anios} años")
        if resto:
            partes.append(f"{resto} mes" if resto == 1 else f"{resto} meses")
        return " y ".join(partes) if partes else "Menos de 1 mes"

    def __str__(self):
        return f"{self.numero_arete} {self.nombre}".strip()


class MovimientoAnimal(ModeloDeEmpresa):
    """Historial de entradas, traslados, ventas, salidas y muertes. Nunca se edita ni se borra."""

    class Tipo(models.TextChoices):
        INGRESO = "ingreso", "Ingreso"
        TRASLADO = "traslado", "Traslado entre fincas"
        VENTA = "venta", "Venta"
        SALIDA = "salida", "Salida de la empresa"
        MUERTE = "muerte", "Muerte"

    animal = models.ForeignKey(Animal, on_delete=models.PROTECT, related_name="movimientos", verbose_name="animal")
    tipo = models.CharField("tipo", max_length=10, choices=Tipo.choices)
    fecha = models.DateField("fecha")
    finca_origen = models.ForeignKey(
        "fincas.Finca", on_delete=models.PROTECT, null=True, blank=True, related_name="+", verbose_name="desde"
    )
    finca_destino = models.ForeignKey(
        "fincas.Finca", on_delete=models.PROTECT, null=True, blank=True, related_name="+", verbose_name="hacia"
    )
    detalle = models.CharField("detalle", max_length=300, blank=True)
    registrado_por = models.ForeignKey(
        "cuentas.Usuario", on_delete=models.SET_NULL, null=True, related_name="+", verbose_name="registrado por"
    )

    relaciones_de_empresa = ("animal", "finca_origen", "finca_destino")

    class Meta:
        verbose_name = "movimiento de animal"
        verbose_name_plural = "movimientos de animales"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.get_tipo_display()} de {self.animal} ({self.fecha})"
