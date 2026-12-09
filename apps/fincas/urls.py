from django.urls import path

from . import views

app_name = "fincas"

urlpatterns = [
    path("", views.VistaListaFincas.as_view(), name="lista"),
    path("nueva/", views.VistaCrearFinca.as_view(), name="crear"),
    path("<int:pk>/", views.VistaDetalleFinca.as_view(), name="detalle"),
    path("<int:pk>/foto/", views.VistaFotoFinca.as_view(), name="foto"),
    path("<int:pk>/editar/", views.VistaEditarFinca.as_view(), name="editar"),
]
