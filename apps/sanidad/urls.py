from django.urls import path

from . import views

app_name = "sanidad"

urlpatterns = [
    path("", views.VistaListaEventos.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearEvento.as_view(), name="crear"),
    path("lote/", views.VistaAplicarEnLote.as_view(), name="aplicar_lote"),
    path("<int:pk>/editar/", views.VistaEditarEvento.as_view(), name="editar"),
]
