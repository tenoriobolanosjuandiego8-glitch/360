from django import forms

from apps.ganaderia.models import Animal
from apps.nucleo.registros import FormularioRegistroAnimal

from .estado import ETIQUETAS
from .models import EventoReproductivo

Tipo = EventoReproductivo.Tipo


class FormularioEventoReproductivo(FormularioRegistroAnimal):
    class Meta:
        model = EventoReproductivo
        fields = ["animal", "tipo", "fecha", "reproductor", "semen", "resultado", "cria", "observaciones"]

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, membresia=membresia, **kwargs)
        self.fields["animal"].queryset = self.fields["animal"].queryset.filter(sexo=Animal.Sexo.HEMBRA)
        en_alcance = Animal.objects.para_membresia(membresia).order_by("numero_arete")
        self.fields["reproductor"].queryset = en_alcance.filter(sexo=Animal.Sexo.MACHO)
        self.fields["reproductor"].empty_label = "Sin registrar"
        self.fields["cria"].queryset = en_alcance
        self.fields["cria"].empty_label = "Sin registrar"
        self.fields["cria"].help_text = "Solo para partos. Debe tener a esta hembra como madre."
        self.fields["resultado"].help_text = "Solo para diagnósticos de gestación."

    def clean(self):
        datos = super().clean()
        tipo, animal = datos.get("tipo"), datos.get("animal") or (self.instance.animal if self.instance.pk else None)
        if tipo is None:
            return datos
        if tipo == Tipo.DIAGNOSTICO and not datos.get("resultado"):
            self.add_error("resultado", "Indica si la hembra quedó gestante o vacía.")
        if tipo == Tipo.MONTA and not datos.get("reproductor"):
            self.add_error("reproductor", "Elige el toro de la monta.")
        if tipo == Tipo.INSEMINACION and not (datos.get("reproductor") or datos.get("semen")):
            self.add_error("semen", "Indica el toro o el semen utilizado.")
        reproductor = datos.get("reproductor")
        if reproductor and animal and reproductor.pk == animal.pk:
            self.add_error("reproductor", "Una hembra no puede ser su propio reproductor.")
        cria = datos.get("cria")
        if cria and animal and cria.madre_id != animal.pk:
            self.add_error("cria", "Esa cría no tiene a esta hembra registrada como madre.")
        # Los campos que no aplican al tipo se limpian para no guardar datos contradictorios.
        if tipo not in (Tipo.MONTA, Tipo.INSEMINACION):
            datos["reproductor"] = None
            datos["semen"] = ""
        if tipo != Tipo.DIAGNOSTICO:
            datos["resultado"] = ""
        if tipo != Tipo.PARTO:
            datos["cria"] = None
        return datos


class FormularioFiltroEstado(forms.Form):
    finca = forms.ModelChoiceField(label="Finca", queryset=None, required=False, empty_label="Todas")
    estado = forms.ChoiceField(label="Estado", required=False, choices=[("", "Todos"), *ETIQUETAS.items()])

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.fincas.models import Finca
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
