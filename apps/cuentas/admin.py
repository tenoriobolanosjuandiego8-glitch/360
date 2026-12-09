from django.contrib import admin

from .models import Usuario


@admin.register(Usuario)
class AdministracionUsuario(admin.ModelAdmin):
    """Vista de plataforma: datos de cuenta de solo lectura (sin contraseñas ni datos de empresas).

    Las cuentas se crean por registro o con ``createsuperuser``.
    """

    list_display = ("correo", "nombres", "apellidos", "esta_activo", "is_superuser", "fecha_registro")
    list_filter = ("esta_activo", "is_superuser")
    search_fields = ("correo", "nombres", "apellidos")
    fields = ("correo", "nombres", "apellidos", "telefono", "esta_activo", "fecha_registro")
    readonly_fields = ("correo", "nombres", "apellidos", "telefono", "fecha_registro")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
