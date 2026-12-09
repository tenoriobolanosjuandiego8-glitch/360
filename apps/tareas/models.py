from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.nucleo.consultas import ConsultaDeEmpresa
from apps.nucleo.models import ModeloDeEmpresa


class ConsultaDeTareas(ConsultaDeEmpresa):
    def para_membresia(self, membresia):
        """Roles con todas las fincas ven todo. El resto ve las tareas de sus fincas y las que le asignaron."""
        consulta = self.filter(empresa_id=membresia.empresa_id)
        if membresia.ve_todas_las_fincas:
            return consulta
        return consulta.filter(Q(finca__in=membresia.ids_fincas_accesibles()) | Q(asignada_a=membresia))


class Tarea(ModeloDeEmpresa):
    class Prioridad(models.TextChoices):
        BAJA = "baja", "Baja"
        MEDIA = "media", "Media"
        ALTA = "alta", "Alta"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        EN_CURSO = "en_curso", "En curso"
        COMPLETADA = "completada", "Completada"
        CANCELADA = "cancelada", "Cancelada"

    titulo = models.CharField("tarea", max_length=150)
    descripcion = models.TextField("detalle", blank=True)
    finca = models.ForeignKey(
        "fincas.Finca", on_delete=models.PROTECT, null=True, blank=True, related_name="tareas", verbose_name="finca",
    )
    asignada_a = models.ForeignKey(
        "empresas.Membresia", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="tareas_asignadas", verbose_name="asignada a",
    )
    prioridad = models.CharField("prioridad", max_length=6, choices=Prioridad.choices, default=Prioridad.MEDIA)
    estado = models.CharField("estado", max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_limite = models.DateField("fecha límite", null=True, blank=True)
    completada_en = models.DateTimeField("completada el", null=True, blank=True, editable=False)
    creada_por = models.ForeignKey(
        "cuentas.Usuario", on_delete=models.SET_NULL, null=True, blank=True, editable=False,
        related_name="+", verbose_name="creada por",
    )

    objects = ConsultaDeTareas.as_manager()
    relaciones_de_empresa = ("finca", "asignada_a")

    class Meta:
        verbose_name = "tarea"
        verbose_name_plural = "tareas"
        ordering = ["fecha_limite", "-id"]
        indexes = [models.Index(fields=["empresa", "estado"]), models.Index(fields=["asignada_a", "estado"])]

    def __str__(self):
        return self.titulo

    @property
    def abierta(self):
        return self.estado in (self.Estado.PENDIENTE, self.Estado.EN_CURSO)

    @property
    def vencida(self):
        return bool(self.abierta and self.fecha_limite and self.fecha_limite < timezone.localdate())

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        if self.asignada_a_id and not self.asignada_a.esta_activa:
            raise ValidationError("La persona asignada ya no está activa en la empresa.")
