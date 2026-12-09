from apps.nucleo.registros import FormularioRegistroAnimal

from .models import Pesaje


class FormularioPesaje(FormularioRegistroAnimal):
    class Meta:
        model = Pesaje
        fields = ["animal", "fecha", "peso_kg", "observaciones"]
