from django.urls import path

from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.VistaListaProductos.as_view(), name="lista"),
    path("nuevo/", views.VistaCrearProducto.as_view(), name="crear"),
    path("<int:pk>/", views.VistaDetalleProducto.as_view(), name="detalle"),
    path("<int:pk>/editar/", views.VistaEditarProducto.as_view(), name="editar"),
    path("<int:pk>/movimiento/", views.VistaMovimientoProducto.as_view(), name="movimiento"),
]
