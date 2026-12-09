from apps.ganaderia.models import Animal

from .estado import TIPOS_DE_ESTADO, calcular_estado
from .models import EventoReproductivo


def estados_de_hembras(membresia, finca=None, codigo=None):
    """Estado reproductivo de las hembras activas dentro del alcance de ``membresia``.

    Hace dos consultas en total (hembras y sus eventos), no una por animal.
    """
    hembras = Animal.objects.para_membresia(membresia).filter(
        sexo=Animal.Sexo.HEMBRA, estado=Animal.Estado.ACTIVO
    ).select_related("finca")
    if finca is not None:
        hembras = hembras.filter(finca=finca)
    return _estados(list(hembras.order_by("numero_arete")), EventoReproductivo.objects.para_membresia(membresia), codigo)


def estados_de_hembras_de_empresa(empresa):
    """Igual que ``estados_de_hembras`` pero para toda la empresa (uso interno: alertas)."""
    hembras = Animal.objects.filter(
        empresa=empresa, sexo=Animal.Sexo.HEMBRA, estado=Animal.Estado.ACTIVO
    ).select_related("finca")
    return _estados(list(hembras.order_by("numero_arete")), EventoReproductivo.objects.filter(empresa=empresa))


def _estados(hembras, eventos, codigo=None):
    eventos_por_animal = {}
    eventos = eventos.filter(animal__in=[h.pk for h in hembras], tipo__in=TIPOS_DE_ESTADO)
    for evento in eventos:
        eventos_por_animal.setdefault(evento.animal_id, []).append(evento)
    filas = []
    for hembra in hembras:
        estado = calcular_estado(eventos_por_animal.get(hembra.pk, []), hembra.especie)
        if codigo and estado.codigo != codigo:
            continue
        filas.append((hembra, estado))
    return filas
