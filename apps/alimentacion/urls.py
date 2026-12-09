from django.urls import path

from . import views

app_name = "alimentacion"

urlpatterns = [
    path("", views.VistaListaAlimentacion.as_view(), name="lista"),
    path("nueva/", views.VistaCrearAlimentacion.as_view(), name="crear"),
    path("<int:pk>/anular/", views.VistaAnularAlimentacion.as_view(), name="anular"),
]
