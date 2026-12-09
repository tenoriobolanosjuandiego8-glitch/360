from django.urls import path

from . import views

app_name = "alertas"

urlpatterns = [
    path("", views.VistaListaAlertas.as_view(), name="lista"),
    path("actualizar/", views.VistaActualizarAlertas.as_view(), name="actualizar"),
    path("<int:pk>/descartar/", views.VistaDescartarAlerta.as_view(), name="descartar"),
]
