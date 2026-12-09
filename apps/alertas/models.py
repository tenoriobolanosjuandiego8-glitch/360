from django.db import models
from django.urls import NoReverseMatch, reverse

from apps.nucleo.consultas import ConsultaDeEmpresa
from apps.nucleo.models import ModeloDeEmpresa


class ConsultaDeAlertas(ConsultaDeEmpresa):
    def para_membresia(self, membresia):
        """Alertas que ``membresia`` puede ver: de su empresa, de sus fincas y de módulos a los que tiene acceso."""
        consulta = self.filter(empresa_id=membresia.empresa_id, permiso__in=list(membresia.permisos))
        if membresia.ve_todas_las_fincas:
            return consulta
        return consulta.filter(finca__in=membresia.ids_fincas_accesibles())


class Alerta(ModeloDeEmpresa):
    """Aviso generado por el sistema (no por una persona) a partir de los datos de la empresa."""

    class Tipo(models.TextChoices):
        TAREA_VENCIDA = "tarea_vencida", "Tarea vencida"
        TAREA_PROXIMA = "tarea_proxima", "Tarea por vencer"
        SANIDAD_PENDIENTE = "sanidad_pendiente", "Aplicación o control pendiente"
        EN_RETIRO = "en_retiro", "Animal en periodo de retiro"
        PARTO_PROXIMO = "parto_proximo", "Parto próximo"
        SIN_DIAGNOSTICO = "sin_diagnostico", "Servicio sin diagnóstico"
        STOCK_BAJO = "stock_bajo", "Existencia baja"

    class Severidad(models.TextChoices):
        INFO = "info", "Informativa"
        AVISO = "aviso", "Aviso"
        URGENTE = "urgente", "Urgente"

    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        DESCARTADA = "descartada", "Descartada"
        RESUELTA = "resuelta", "Resuelta"

    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    clave = models.CharField("clave", max_length=80, help_text="Identifica la causa para no repetir la alerta.")
    severidad = models.CharField("severidad", max_length=8, choices=Severidad.choices)
    titulo = models.CharField("título", max_length=150)
    detalle = models.CharField("detalle", max_length=250, blank=True)
    permiso = models.CharField("permiso necesario para verla", max_length=40)
    finca = models.ForeignKey("fincas.Finca", on_delete=models.SET_NULL, null=True, blank=True, related_name="alertas")
    enlace_nombre = models.CharField(max_length=60, blank=True)
    enlace_pk = models.PositiveIntegerField(null=True, blank=True)
    fecha_referencia = models.DateField("fecha de referencia", null=True, blank=True)
    estado = models.CharField("estado", max_length=10, choices=Estado.choices, default=Estado.ACTIVA)
    descartada_por = models.ForeignKey(
        "cuentas.Usuario", on_delete=models.SET_NULL, null=True, blank=True, editable=False, related_name="+",
    )

    objects = ConsultaDeAlertas.as_manager()
    relaciones_de_empresa = ("finca",)

    class Meta:
        verbose_name = "alerta"
        verbose_name_plural = "alertas"
        ordering = ["-actualizado_en"]
        constraints = [models.UniqueConstraint(fields=["empresa", "clave"], name="alerta_unica_por_causa")]
        indexes = [models.Index(fields=["empresa", "estado"])]

    def __str__(self):
        return self.titulo

    def url(self, slug_empresa):
        if not self.enlace_nombre:
            return ""
        kwargs = {"slug_empresa": slug_empresa}
        if self.enlace_pk:
            kwargs["pk"] = self.enlace_pk
        try:
            return reverse(self.enlace_nombre, kwargs=kwargs)
        except NoReverseMatch:
            return ""
