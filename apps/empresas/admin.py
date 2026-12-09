from django.contrib import admin

from .models import Empresa


@admin.register(Empresa)
class AdministracionEmpresa(admin.ModelAdmin):
    """Gestión de plataforma: solo metadatos de la empresa (activar o suspender).

    No se registran modelos operativos (animales, finanzas...) para respetar la privacidad
    de cada empresa; el soporte con acceso a datos privados se diseñará con auditoría.
    """

    list_display = ("nombre", "slug", "nit", "departamento", "municipio", "activa", "creado_en")
    list_filter = ("activa",)
    search_fields = ("nombre", "nit", "slug")
    fields = ("nombre", "slug", "nit", "departamento", "municipio", "activa", "creado_en")
    readonly_fields = ("nombre", "slug", "nit", "departamento", "municipio", "creado_en")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
