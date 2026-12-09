from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from apps.nucleo.archivos import RutaPrivada, validadores_de_imagen
from apps.nucleo.models import ModeloConFechas

from .roles import PERMISOS_POR_ROL, ROLES_CON_TODAS_LAS_FINCAS, Rol


class Empresa(ModeloConFechas):
    nombre = models.CharField("nombre comercial", max_length=150)
    razon_social = models.CharField("razón social", max_length=200, blank=True)
    nit = models.CharField("NIT", max_length=30, blank=True)
    descripcion = models.TextField("descripción", blank=True)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    correo = models.EmailField("correo", blank=True)
    direccion = models.CharField("dirección", max_length=200, blank=True)
    departamento = models.CharField("departamento", max_length=100, blank=True)
    municipio = models.CharField("municipio", max_length=100, blank=True)
    logo = models.ImageField("logo", upload_to=RutaPrivada("logo"), blank=True, validators=validadores_de_imagen())
    slug = models.SlugField(max_length=60, unique=True, editable=False)
    activa = models.BooleanField("activa", default=True)
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        editable=False,
        related_name="empresas_creadas",
    )

    class Meta:
        verbose_name = "empresa"
        verbose_name_plural = "empresas"
        ordering = ["nombre"]

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.nombre)[:40] or "empresa"
            slug = base
            contador = 2
            while Empresa.objects.filter(slug=slug).exists():
                slug = f"{base}-{contador}"
                contador += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class Membresia(ModeloConFechas):
    """Vincula un usuario con una empresa y define su rol allí."""

    class Estado(models.TextChoices):
        ACTIVA = "activa", "Activa"
        SUSPENDIDA = "suspendida", "Suspendida"
        RETIRADA = "retirada", "Retirada"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membresias")
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="membresias")
    rol = models.CharField("rol", max_length=20, choices=Rol.choices)
    estado = models.CharField("estado", max_length=12, choices=Estado.choices, default=Estado.ACTIVA)

    class Meta:
        verbose_name = "membresía"
        verbose_name_plural = "membresías"
        constraints = [
            models.UniqueConstraint(fields=["usuario", "empresa"], name="membresia_unica_por_usuario_y_empresa"),
            # Una empresa tiene como máximo un propietario activo.
            models.UniqueConstraint(
                fields=["empresa"],
                condition=Q(rol="propietario", estado="activa"),
                name="un_propietario_activo_por_empresa",
            ),
        ]

    @property
    def esta_activa(self):
        return self.estado == self.Estado.ACTIVA

    @property
    def permisos(self):
        if not self.esta_activa:
            return frozenset()
        return PERMISOS_POR_ROL.get(self.rol, frozenset())

    def tiene_permiso(self, codigo):
        return codigo in self.permisos

    @property
    def ve_todas_las_fincas(self):
        return self.esta_activa and self.rol in ROLES_CON_TODAS_LAS_FINCAS

    def ids_fincas_accesibles(self):
        """Subconsulta con los ids de finca asignados (relación definida en apps.fincas)."""
        return self.acceso_fincas.values_list("finca_id", flat=True)

    def __str__(self):
        return f"{self.usuario} en {self.empresa} ({self.get_rol_display()})"


class Invitacion(ModeloConFechas):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        ACEPTADA = "aceptada", "Aceptada"
        RECHAZADA = "rechazada", "Rechazada"
        REVOCADA = "revocada", "Revocada"

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="invitaciones")
    correo = models.EmailField("correo invitado")
    rol = models.CharField("rol", max_length=20, choices=Rol.choices)
    codigo = models.CharField("código", max_length=12, unique=True, editable=False)
    token = models.CharField(max_length=64, unique=True, editable=False)
    estado = models.CharField("estado", max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    vence_en = models.DateTimeField("vence")
    invitada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="invitaciones_enviadas"
    )
    aceptada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="invitaciones_aceptadas",
    )
    aceptada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "invitación"
        verbose_name_plural = "invitaciones"
        ordering = ["-creado_en"]

    @property
    def esta_vencida(self):
        return self.vence_en <= timezone.now()

    @property
    def es_utilizable(self):
        return self.estado == self.Estado.PENDIENTE and not self.esta_vencida

    @property
    def estado_visible(self):
        """Estado para mostrar: una pendiente que ya venció se muestra como vencida."""
        if self.estado == self.Estado.PENDIENTE and self.esta_vencida:
            return "Vencida"
        return self.get_estado_display()

    def __str__(self):
        return f"Invitación de {self.correo} a {self.empresa}"
