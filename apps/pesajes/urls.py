from django.urls import path

from . import views

app_name = "pesajes"

urlpatterns = [
    path("", views.VistaListaPesajes.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearPesaje.as_view(), name="crear"),
    path("animal/<int:pk>/", views.VistaHistorialDePeso.as_view(), name="historial"),
    path("<int:pk>/editar/", views.VistaEditarPesaje.as_view(), name="editar"),
]
