from django.core.exceptions import ValidationError
from django.db import models

from apps.nucleo.consultas import ConsultaDeRegistros
from apps.nucleo.models import ModeloDeRegistroAnimal

# Días de gestación aproximados por especie.
DIAS_DE_GESTACION = {
    "bovino": 283, "bufalino": 310, "ovino": 150, "caprino": 150, "equino": 340, "porcino": 114,
}


class EventoReproductivo(ModeloDeRegistroAnimal):
    """Celos, servicios, diagnósticos de gestación, partos y abortos de una hembra."""

    class Tipo(models.TextChoices):
        CELO = "celo", "Celo"
        MONTA = "monta", "Monta natural"
        INSEMINACION = "inseminacion", "Inseminación"
        DIAGNOSTICO = "diagnostico", "Diagnóstico de gestación"
        PARTO = "parto", "Parto"
        ABORTO = "aborto", "Aborto"
        SECADO = "secado", "Secado"

    class Resultado(models.TextChoices):
        GESTANTE = "gestante", "Gestante"
        VACIA = "vacia", "Vacía"

    tipo = models.CharField("tipo", max_length=15, choices=Tipo.choices)
    reproductor = models.ForeignKey(
        "ganaderia.Animal", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+", verbose_name="toro o reproductor",
    )
    semen = models.CharField("semen o pajilla", max_length=120, blank=True,
                             help_text="Para inseminación, o si el toro no está registrado.")
    resultado = models.CharField("resultado", max_length=10, choices=Resultado.choices, blank=True)
    cria = models.ForeignKey(
        "ganaderia.Animal", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+", verbose_name="cría",
    )

    objects = ConsultaDeRegistros.as_manager()
    relaciones_de_empresa = ("animal", "reproductor", "cria")

    class Meta:
        verbose_name = "evento reproductivo"
        verbose_name_plural = "eventos reproductivos"
        ordering = ["-fecha", "-id"]
        indexes = [models.Index(fields=["empresa", "fecha"]), models.Index(fields=["animal", "fecha"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.animal} · {self.fecha:%d/%m/%Y}"

    def verificar_consistencia_de_empresa(self):
        super().verificar_consistencia_de_empresa()
        if self.animal.sexo != "hembra":
            raise ValidationError("Los eventos reproductivos solo se registran en hembras.")
        if self.reproductor_id and self.reproductor.sexo != "macho":
            raise ValidationError("El reproductor debe ser un macho.")
        if self.reproductor_id == self.animal_id and self.reproductor_id:
            raise ValidationError("Un animal no puede ser su propio reproductor.")
        if self.cria_id and self.cria.madre_id != self.animal_id:
            raise ValidationError("La cría debe tener a este animal registrado como madre.")

    def resumen(self):
        partes = []
        if self.reproductor_id:
            partes.append(f"Toro {self.reproductor.numero_arete}")
        if self.semen:
            partes.append(self.semen)
        if self.resultado:
            partes.append(self.get_resultado_display())
        if self.cria_id:
            partes.append(f"Cría {self.cria.numero_arete}")
        return " · ".join(partes) or "—"
