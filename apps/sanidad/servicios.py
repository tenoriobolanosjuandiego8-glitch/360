"""Reglas de negocio de sanidad."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q

from apps.auditoria.servicios import registrar_accion
from apps.ganaderia.models import Animal, Lote

from .models import EventoSanitario

CAMPOS_DEL_EVENTO = (
    "tipo", "fecha", "producto", "dosis", "diagnostico", "periodo_retiro_dias",
    "proxima_fecha", "aplicado_por", "observaciones",
)


@transaction.atomic
def aplicar_en_lote(*, lote, datos, membresia, solicitud=None):
    """Crea el mismo evento para cada animal activo del lote.

    Devuelve ``(aplicados, omitidos)``: se omiten los animales nacidos después de la fecha.
    """
    if not membresia.tiene_permiso("salud.administrar"):
        raise PermissionDenied
    if not Lote.objects.para_membresia(membresia).filter(pk=lote.pk).exists():
        raise PermissionDenied
    fecha = datos["fecha"]
    animales = Animal.objects.para_membresia(membresia).filter(lote=lote, estado=Animal.Estado.ACTIVO)
    elegibles = list(animales.filter(Q(fecha_nacimiento__isnull=True) | Q(fecha_nacimiento__lte=fecha)))
    if not elegibles:
        raise ValidationError("Ese lote no tiene animales activos a los que aplicar el registro.")
    omitidos = animales.count() - len(elegibles)
    for animal in elegibles:
        EventoSanitario(
            empresa=membresia.empresa, animal=animal, registrado_por=membresia.usuario,
            **{campo: datos.get(campo) for campo in CAMPOS_DEL_EVENTO},
        ).save()
    registrar_accion(
        accion="sanidad.aplicado_en_lote", modulo="sanidad", usuario=membresia.usuario,
        empresa=membresia.empresa, instancia=lote,
        resumen=f"{datos['tipo']} aplicado a {len(elegibles)} animales del lote {lote.nombre}",
        cambios={"animales": len(elegibles), "omitidos": omitidos}, solicitud=solicitud,
    )
    return len(elegibles), omitidos


def retiro_vigente(animal, fecha):
    """Fecha en que termina el retiro que cubre ``fecha``, o ``None`` si no hay retiro vigente."""
    fin_mas_lejano = None
    eventos = EventoSanitario.objects.filter(
        animal=animal, empresa_id=animal.empresa_id, periodo_retiro_dias__gt=0, fecha__lte=fecha
    )
    for evento in eventos:
        fin = evento.fin_de_retiro
        if fin >= fecha and (fin_mas_lejano is None or fin > fin_mas_lejano):
            fin_mas_lejano = fin
    return fin_mas_lejano
