"""Estado reproductivo de una hembra, deducido de su último evento relevante."""
from dataclasses import dataclass
from datetime import date, timedelta

from django.utils import timezone

from .models import DIAS_DE_GESTACION, EventoReproductivo

Tipo = EventoReproductivo.Tipo
SERVICIOS = (Tipo.MONTA, Tipo.INSEMINACION)
TIPOS_DE_ESTADO = (Tipo.MONTA, Tipo.INSEMINACION, Tipo.DIAGNOSTICO, Tipo.PARTO, Tipo.ABORTO)

ETIQUETAS = {
    "sin_datos": "Sin datos",
    "servida": "Servida, falta diagnóstico",
    "gestante": "Gestante",
    "parida": "Parida",
    "vacia": "Vacía",
}


@dataclass(frozen=True)
class EstadoReproductivo:
    codigo: str
    fecha_servicio: date | None = None
    fecha_probable_parto: date | None = None
    dias_para_parto: int | None = None

    @property
    def etiqueta(self):
        return ETIQUETAS[self.codigo]


def calcular_estado(eventos, especie, hoy=None):
    """``eventos``: cualquier iterable de eventos de UNA hembra, en cualquier orden."""
    hoy = hoy or timezone.localdate()
    relevantes = sorted((e for e in eventos if e.tipo in TIPOS_DE_ESTADO), key=lambda e: (e.fecha, e.id or 0))
    if not relevantes:
        return EstadoReproductivo("sin_datos")
    ultimo = relevantes[-1]
    if ultimo.tipo == Tipo.PARTO:
        return EstadoReproductivo("parida")
    if ultimo.tipo == Tipo.ABORTO:
        return EstadoReproductivo("vacia")
    if ultimo.tipo in SERVICIOS:
        return EstadoReproductivo("servida", fecha_servicio=ultimo.fecha)
    if ultimo.resultado != EventoReproductivo.Resultado.GESTANTE:
        return EstadoReproductivo("vacia")
    # Gestante: el servicio que la preñó es el último posterior al último parto o aborto.
    servicio = None
    for evento in reversed(relevantes[:-1]):
        if evento.tipo in (Tipo.PARTO, Tipo.ABORTO):
            break
        if evento.tipo in SERVICIOS:
            servicio = evento
            break
    if servicio is None:
        return EstadoReproductivo("gestante")
    probable = servicio.fecha + timedelta(days=DIAS_DE_GESTACION.get(especie, 283))
    return EstadoReproductivo("gestante", servicio.fecha, probable, (probable - hoy).days)
