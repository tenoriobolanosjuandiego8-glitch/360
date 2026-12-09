from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.VistaListaReportes.as_view(), name="reportes"),
    path("<slug:reporte>/", views.VistaReporte.as_view(), name="reporte"),
]
