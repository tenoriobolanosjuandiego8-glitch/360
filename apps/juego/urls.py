from django.urls import path

from . import views

app_name = "juego"

urlpatterns = [
    path("", views.VistaJuego.as_view(), name="jugar"),
    path("hacienda/", views.VistaHacienda.as_view(), name="hacienda"),
    path("hacienda/guardar/", views.VistaGuardarHacienda.as_view(), name="hacienda_guardar"),
    path("puntaje/", views.VistaGuardarPuntaje.as_view(), name="puntaje"),
]
