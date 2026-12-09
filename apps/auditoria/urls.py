from django.urls import path

from . import views

app_name = "auditoria"

urlpatterns = [
    path("", views.VistaActividad.as_view(), name="actividad"),
]
