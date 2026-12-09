from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class AdministradorDeUsuarios(BaseUserManager):
    """Los nombres ``create_user`` y ``create_superuser`` los exige Django (createsuperuser)."""

    use_in_migrations = True

    def _crear_usuario(self, correo, password, **extra):
        if not correo:
            raise ValueError("El correo electrónico es obligatorio.")
        correo = self.normalize_email(correo).lower()
        usuario = self.model(correo=correo, **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, correo, password=None, **extra):
        extra.setdefault("es_staff", False)
        extra.setdefault("is_superuser", False)
        return self._crear_usuario(correo, password, **extra)

    def create_superuser(self, correo, password=None, **extra):
        extra.setdefault("es_staff", True)
        extra.setdefault("is_superuser", True)
        if not extra["es_staff"] or not extra["is_superuser"]:
            raise ValueError("El superusuario debe tener es_staff e is_superuser en True.")
        return self._crear_usuario(correo, password, **extra)

    def get_by_natural_key(self, correo):
        # El ingreso no distingue mayúsculas en el correo.
        return self.get(correo__iexact=correo)


class Usuario(AbstractBaseUser, PermissionsMixin):
    """Cuenta personal. Un usuario puede pertenecer a varias empresas (ver Membresia).

    ``is_superuser`` identifica al administrador global de la plataforma; no concede
    acceso a los datos operativos de ninguna empresa.
    """

    correo = models.EmailField("correo electrónico", unique=True)
    nombres = models.CharField("nombres", max_length=150)
    apellidos = models.CharField("apellidos", max_length=150)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    esta_activo = models.BooleanField("activo", default=True)
    es_staff = models.BooleanField("acceso al panel de plataforma", default=False)
    fecha_registro = models.DateTimeField("fecha de registro", default=timezone.now)

    objects = AdministradorDeUsuarios()

    EMAIL_FIELD = "correo"
    USERNAME_FIELD = "correo"
    REQUIRED_FIELDS = ["nombres", "apellidos"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    # Django (autenticación y panel de administración) lee estos dos nombres en inglés.
    @property
    def is_active(self):
        return self.esta_activo

    @is_active.setter
    def is_active(self, valor):
        self.esta_activo = valor

    @property
    def is_staff(self):
        return self.es_staff

    @is_staff.setter
    def is_staff(self, valor):
        self.es_staff = valor

    def save(self, *args, **kwargs):
        self.correo = self.correo.strip().lower()
        super().save(*args, **kwargs)

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}".strip()

    def get_full_name(self):
        return self.nombre_completo

    def get_short_name(self):
        return self.nombres

    def __str__(self):
        return self.correo
