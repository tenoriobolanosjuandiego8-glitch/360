from django.urls import path

from . import views

app_name = "finanzas"

urlpatterns = [
    path("", views.VistaListaTransacciones.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearTransaccion.as_view(), name="crear"),
    path("exportar/", views.VistaExportarTransacciones.as_view(), name="exportar"),
    path("resumen/", views.VistaResumenFinanciero.as_view(), name="resumen"),
    path("<int:pk>/editar/", views.VistaEditarTransaccion.as_view(), name="editar"),
]
