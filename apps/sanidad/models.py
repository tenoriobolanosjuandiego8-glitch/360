from datetime import timedelta

from django.db import models
from django.utils import timezone

from apps.nucleo.consultas import ConsultaDeRegistros
from apps.nucleo.models import ModeloDeRegistroAnimal


class EventoSanitario(ModeloDeRegistroAnimal):
    """Vacunas, desparasitaciones, tratamientos y demás atención sanitaria de un animal."""

    class Tipo(models.TextChoices):
        VACUNACION = "vacunacion", "Vacunación"
        DESPARASITACION = "desparasitacion", "Desparasitación"
        TRATAMIENTO = "tratamiento", "Tratamiento de una enfermedad"
        VITAMINAS = "vitaminas", "Vitaminas o suplemento"
        EXAMEN = "examen", "Examen o diagnóstico"
        CIRUGIA = "cirugia", "Cirugía o procedimiento"
        OTRO = "otro", "Otro"

    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    producto = models.CharField("producto o medicamento", max_length=120, blank=True)
    dosis = models.CharField("dosis", max_length=60, blank=True)
    diagnostico = models.CharField("diagnóstico o motivo", max_length=200, blank=True)
    periodo_retiro_dias = models.PositiveSmallIntegerField(
        "días de retiro", default=0,
        help_text="Días que deben pasar antes de vender leche o carne de este animal.",
    )
    proxima_fecha = models.DateField(
        "próxima aplicación o control", null=True, blank=True,
        help_text="Con esta fecha, más adelante, te avisaremos del refuerzo o control.",
    )
    aplicado_por = models.CharField("aplicado por", max_length=120, blank=True)

    objects = ConsultaDeRegistros.as_manager()

    class Meta:
        verbose_name = "evento sanitario"
        verbose_name_plural = "eventos sanitarios"
        ordering = ["-fecha", "-id"]
        indexes = [models.Index(fields=["empresa", "fecha"]), models.Index(fields=["animal", "fecha"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.animal} · {self.fecha:%d/%m/%Y}"

    @property
    def fin_de_retiro(self):
        if not self.periodo_retiro_dias:
            return None
        return self.fecha + timedelta(days=self.periodo_retiro_dias)

    @property
    def en_retiro(self):
        fin = self.fin_de_retiro
        return fin is not None and fin >= timezone.localdate()

    def resumen(self):
        partes = [self.producto, self.dosis, self.diagnostico]
        return " · ".join(p for p in partes if p) or "—"
