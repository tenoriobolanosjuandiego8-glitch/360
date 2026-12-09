from django.urls import path

from . import views

app_name = "empleados"

urlpatterns = [
    path("", views.VistaListaEmpleados.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearEmpleado.as_view(), name="crear"),
    path("<int:pk>/", views.VistaDetalleEmpleado.as_view(), name="detalle"),
    path("<int:pk>/editar/", views.VistaEditarEmpleado.as_view(), name="editar"),
]
