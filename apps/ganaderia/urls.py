from django.urls import path

from . import views

app_name = "ganaderia"

urlpatterns = [
    path("", views.VistaListaAnimales.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearAnimal.as_view(), name="crear"),
    path("exportar/", views.VistaExportarAnimales.as_view(), name="exportar"),
    path("razas/", views.VistaListaRazas.as_view(), name="razas"),
    path("razas/nueva/", views.VistaCrearRaza.as_view(), name="raza_crear"),
    path("razas/<int:pk>/editar/", views.VistaEditarRaza.as_view(), name="raza_editar"),
    path("lotes/", views.VistaListaLotes.as_view(), name="lotes"),
    path("lotes/nuevo/", views.VistaCrearLote.as_view(), name="lote_crear"),
    path("lotes/<int:pk>/editar/", views.VistaEditarLote.as_view(), name="lote_editar"),
    path("<int:pk>/", views.VistaDetalleAnimal.as_view(), name="detalle"),
    path("<int:pk>/editar/", views.VistaEditarAnimal.as_view(), name="editar"),
    path("<int:pk>/movimiento/", views.VistaMovimientoAnimal.as_view(), name="movimiento"),
    path("<int:pk>/foto/", views.VistaFotoAnimal.as_view(), name="foto"),
]
