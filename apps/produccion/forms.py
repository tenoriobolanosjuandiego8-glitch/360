from apps.ganaderia.models import Animal
from apps.nucleo.registros import FormularioRegistroAnimal

from .models import ProduccionLeche


class FormularioProduccionLeche(FormularioRegistroAnimal):
    class Meta:
        model = ProduccionLeche
        fields = ["animal", "fecha", "jornada", "litros", "observaciones"]

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, membresia=membresia, **kwargs)
        self.fields["animal"].queryset = self.fields["animal"].queryset.filter(sexo=Animal.Sexo.HEMBRA)
