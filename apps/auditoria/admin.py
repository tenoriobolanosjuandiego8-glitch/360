from django.contrib import admin

from .models import RegistroAuditoria


@admin.register(RegistroAuditoria)
class AdministracionRegistroAuditoria(admin.ModelAdmin):
    list_display = ("creado_en", "accion", "modulo", "empresa", "usuario", "tipo_objeto", "id_objeto")
    list_filter = ("modulo", "accion")
    search_fields = ("accion", "resumen", "usuario__correo")
    date_hierarchy = "creado_en"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
