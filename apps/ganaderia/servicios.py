"""Reglas de negocio de animales: registro y movimientos."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import Finca

from .models import Animal, MovimientoAnimal

Tipo = MovimientoAnimal.Tipo

ESTADO_RESULTANTE = {
    Tipo.VENTA: Animal.Estado.VENDIDO,
    Tipo.SALIDA: Animal.Estado.INACTIVO,
    Tipo.MUERTE: Animal.Estado.MUERTO,
}


@transaction.atomic
def crear_animal(*, formulario, membresia, solicitud=None):
    """Guarda el animal que valida ``formulario`` y deja su ingreso en el historial."""
    if not membresia.tiene_permiso("animales.administrar"):
        raise PermissionDenied
    formulario.instance.empresa = membresia.empresa
    animal = formulario.save()
    MovimientoAnimal.objects.create(
        empresa=membresia.empresa, animal=animal, tipo=Tipo.INGRESO, fecha=timezone.localdate(),
        finca_destino=animal.finca, detalle=animal.procedencia[:300], registrado_por=membresia.usuario,
    )
    registrar_accion(
        accion="animal.creado", modulo="ganaderia", usuario=membresia.usuario,
        empresa=membresia.empresa, instancia=animal,
        resumen=f"Animal registrado: {animal.numero_arete}", solicitud=solicitud,
    )
    return animal


@transaction.atomic
def registrar_movimiento(*, animal, membresia, tipo, fecha, detalle="", finca_destino=None, solicitud=None):
    """Traslada, vende, da de baja o registra la muerte de un animal activo."""
    if not membresia.tiene_permiso("animales.administrar"):
        raise PermissionDenied
    # El animal debe estar dentro del alcance de quien lo mueve (empresa y fincas asignadas).
    if not Animal.objects.para_membresia(membresia).filter(pk=animal.pk).exists():
        raise PermissionDenied
    animal = Animal.objects.select_for_update().get(pk=animal.pk)

    if tipo not in (Tipo.TRASLADO, Tipo.VENTA, Tipo.SALIDA, Tipo.MUERTE):
        raise ValidationError("Tipo de movimiento no válido.")
    if animal.estado != Animal.Estado.ACTIVO:
        raise ValidationError("Solo se pueden mover animales activos.")
    if fecha > timezone.localdate():
        raise ValidationError("La fecha no puede ser futura.")

    finca_origen = animal.finca
    if tipo == Tipo.TRASLADO:
        if finca_destino is None:
            raise ValidationError("Elige la finca de destino.")
        accesible = Finca.objects.para_membresia(membresia).filter(
            pk=finca_destino.pk, estado=Finca.Estado.ACTIVA
        ).exists()
        if not accesible:
            raise ValidationError("La finca de destino no está disponible para ti.")
        if finca_destino.pk == animal.finca_id:
            raise ValidationError("El animal ya está en esa finca.")
        animal.finca = finca_destino
        animal.lote = None  # un lote pertenece a una sola finca
    else:
        finca_destino = None
        animal.estado = ESTADO_RESULTANTE[tipo]
    animal.save()

    movimiento = MovimientoAnimal.objects.create(
        empresa=membresia.empresa, animal=animal, tipo=tipo, fecha=fecha,
        finca_origen=finca_origen, finca_destino=finca_destino,
        detalle=(detalle or "")[:300], registrado_por=membresia.usuario,
    )
    registrar_accion(
        accion=f"animal.{tipo}", modulo="ganaderia", usuario=membresia.usuario,
        empresa=membresia.empresa, instancia=animal,
        resumen=f"{movimiento.get_tipo_display()}: {animal.numero_arete}", solicitud=solicitud,
    )
    return movimiento
