from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from apps.nucleo.archivos import RutaPrivada, validadores_de_imagen
from apps.nucleo.consultas import ConsultaPorFinca
from apps.nucleo.models import ModeloConFechas, ModeloDeEmpresa


class ConsultaDeFincas(ConsultaPorFinca):
    campo_finca = "pk"


class Finca(ModeloDeEmpresa):
    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        INACTIVA = "inactiva", "Inactiva"

    nombre = models.CharField("nombre", max_length=150)
    departamento = models.CharField("departamento", max_length=100, blank=True)
    municipio = models.CharField("municipio", max_length=100, blank=True)
    direccion = models.CharField("dirección o referencia", max_length=200, blank=True)
    area_hectareas = models.DecimalField("área (ha)", max_digits=10, decimal_places=2, null=True, blank=True)
    capacidad = models.PositiveIntegerField("capacidad aproximada (animales)", null=True, blank=True)
    descripcion = models.TextField("descripción", blank=True)
    responsable = models.ForeignKey(
        "empresas.Membresia",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fincas_a_cargo",
        verbose_name="responsable",
    )
    estado = models.CharField("estado", max_length=10, choices=Estado.choices, default=Estado.ACTIVA)
    foto = models.ImageField(
        "fotografía", upload_to=RutaPrivada("fincas"), blank=True, validators=validadores_de_imagen()
    )

    objects = ConsultaDeFincas.as_manager()
    relaciones_de_empresa = ("responsable",)

    class Meta:
        verbose_name = "finca"
        verbose_name_plural = "fincas"
        ordering = ["nombre"]
        constraints = [
            models.UniqueConstraint(Lower("nombre"), "empresa", name="nombre_de_finca_unico_por_empresa"),
        ]

    def __str__(self):
        return self.nombre


class AccesoFinca(ModeloConFechas):
    """Finca a la que un miembro (con rol restringido por finca) puede acceder."""

    membresia = models.ForeignKey(
        "empresas.Membresia", on_delete=models.CASCADE, related_name="acceso_fincas"
    )
    finca = models.ForeignKey(Finca, on_delete=models.CASCADE, related_name="accesos")

    class Meta:
        verbose_name = "acceso a finca"
        verbose_name_plural = "accesos a fincas"
        constraints = [
            models.UniqueConstraint(fields=["membresia", "finca"], name="acceso_a_finca_unico"),
        ]

    def save(self, *args, **kwargs):
        if self.membresia.empresa_id != self.finca.empresa_id:
            raise ValidationError("La finca y el miembro pertenecen a empresas distintas.")
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.membresia} → {self.finca}"


class FincaDeInvitacion(ModeloConFechas):
    """Fincas que se otorgarán al aceptar una invitación."""

    invitacion = models.ForeignKey(
        "empresas.Invitacion", on_delete=models.CASCADE, related_name="fincas_otorgadas"
    )
    finca = models.ForeignKey(Finca, on_delete=models.CASCADE, related_name="invitaciones_otorgadas")

    class Meta:
        verbose_name = "finca de invitación"
        verbose_name_plural = "fincas de invitación"
        constraints = [
            models.UniqueConstraint(fields=["invitacion", "finca"], name="finca_de_invitacion_unica"),
        ]

    def save(self, *args, **kwargs):
        if self.invitacion.empresa_id != self.finca.empresa_id:
            raise ValidationError("La finca no pertenece a la empresa de la invitación.")
        super().save(*args, **kwargs)
