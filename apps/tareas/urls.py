from django.urls import path

from . import views

app_name = "tareas"

urlpatterns = [
    path("", views.VistaListaTareas.as_view(), name="lista"),
    path("nueva/", views.VistaCrearTarea.as_view(), name="crear"),
    path("<int:pk>/editar/", views.VistaEditarTarea.as_view(), name="editar"),
    path("<int:pk>/<slug:accion>/", views.VistaCambiarEstadoTarea.as_view(), name="cambiar_estado"),
]
