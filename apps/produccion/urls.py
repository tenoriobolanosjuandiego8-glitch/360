from django.urls import path

from . import views

app_name = "produccion"

urlpatterns = [
    path("", views.VistaListaProduccion.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearProduccion.as_view(), name="crear"),
    path("resumen/", views.VistaResumenProduccion.as_view(), name="resumen"),
    path("<int:pk>/editar/", views.VistaEditarProduccion.as_view(), name="editar"),
]
