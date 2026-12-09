from django.urls import path

from . import views

app_name = "reproduccion"

urlpatterns = [
    path("", views.VistaListaEventos.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearEvento.as_view(), name="crear"),
    path("estado/", views.VistaEstadoReproductivo.as_view(), name="estado"),
    path("<int:pk>/editar/", views.VistaEditarEvento.as_view(), name="editar"),
]
