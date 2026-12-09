"""Reglas de negocio de tareas."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import Finca

from .forms import personas_asignables
from .models import Tarea

Estado = Tarea.Estado

# Transiciones permitidas: desde qué estados se puede llegar a cada uno.
TRANSICIONES = {
    Estado.EN_CURSO: (Estado.PENDIENTE,),
    Estado.COMPLETADA: (Estado.PENDIENTE, Estado.EN_CURSO),
    Estado.CANCELADA: (Estado.PENDIENTE, Estado.EN_CURSO),
    Estado.PENDIENTE: (Estado.EN_CURSO, Estado.COMPLETADA, Estado.CANCELADA),  # reabrir
}


def puede_cambiar_estado(tarea, membresia, nuevo_estado):
    """Quien administra tareas puede todo; quien solo completa, únicamente las que le asignaron."""
    if membresia.tiene_permiso("tareas.administrar"):
        return True
    es_suya = tarea.asignada_a_id == membresia.pk
    if nuevo_estado in (Estado.EN_CURSO, Estado.COMPLETADA):
        return membresia.tiene_permiso("tareas.completar") and es_suya
    return False


@transaction.atomic
def guardar_tarea(*, formulario, membresia, solicitud=None):
    if not membresia.tiene_permiso("tareas.administrar"):
        raise PermissionDenied
    finca = formulario.cleaned_data.get("finca")
    if finca and not Finca.objects.para_membresia(membresia).filter(pk=finca.pk).exists():
        raise PermissionDenied
    persona = formulario.cleaned_data.get("asignada_a")
    if persona and not personas_asignables(membresia, finca).filter(pk=persona.pk).exists():
        raise PermissionDenied
    nueva = formulario.instance.pk is None
    formulario.instance.empresa = membresia.empresa
    if nueva:
        formulario.instance.creada_por = membresia.usuario
    tarea = formulario.save()
    registrar_accion(
        accion=f"tareas.{'creada' if nueva else 'actualizada'}", modulo="tareas", usuario=membresia.usuario,
        empresa=membresia.empresa, instancia=tarea, resumen=f"Tarea: {tarea.titulo[:80]}",
        cambios={} if nueva else {"campos": sorted(formulario.changed_data)}, solicitud=solicitud,
    )
    return tarea


@transaction.atomic
def cambiar_estado(*, tarea, membresia, nuevo_estado, solicitud=None):
    if nuevo_estado not in TRANSICIONES:
        raise ValidationError("Estado no válido.")
    if not Tarea.objects.para_membresia(membresia).filter(pk=tarea.pk).exists():
        raise PermissionDenied
    tarea = Tarea.objects.select_for_update().get(pk=tarea.pk)
    if not puede_cambiar_estado(tarea, membresia, nuevo_estado):
        raise PermissionDenied
    if tarea.estado == nuevo_estado or tarea.estado not in TRANSICIONES[nuevo_estado]:
        raise ValidationError("Esa tarea no puede pasar a ese estado.")
    tarea.estado = nuevo_estado
    tarea.completada_en = timezone.now() if nuevo_estado == Estado.COMPLETADA else None
    tarea.save(update_fields=["estado", "completada_en", "actualizado_en"])
    registrar_accion(
        accion=f"tareas.{nuevo_estado}", modulo="tareas", usuario=membresia.usuario, empresa=membresia.empresa,
        instancia=tarea, resumen=f"Tarea {tarea.get_estado_display().lower()}: {tarea.titulo[:80]}", solicitud=solicitud,
    )
    return tarea
