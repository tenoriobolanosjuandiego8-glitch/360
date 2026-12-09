from django.conf import settings
from django.db import models


class RegistroAuditoria(models.Model):
    """Registro inmutable de operaciones importantes."""

    empresa = models.ForeignKey(
        "empresas.Empresa",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_auditoria",
        verbose_name="empresa",
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_auditoria",
        verbose_name="usuario",
    )
    accion = models.CharField("acción", max_length=60)
    modulo = models.CharField("módulo", max_length=40)
    tipo_objeto = models.CharField("tipo de registro", max_length=60, blank=True)
    id_objeto = models.CharField("id del registro", max_length=64, blank=True)
    resumen = models.CharField("resumen", max_length=255, blank=True)
    cambios = models.JSONField("detalle", default=dict, blank=True)
    direccion_ip = models.GenericIPAddressField("IP", null=True, blank=True)
    creado_en = models.DateTimeField("fecha y hora", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"
        ordering = ["-creado_en", "-id"]
        indexes = [models.Index(fields=["empresa", "-creado_en"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError("Los registros de auditoría no se pueden modificar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Los registros de auditoría no se pueden eliminar.")

    def __str__(self):
        return f"{self.creado_en:%Y-%m-%d %H:%M} {self.accion}"
