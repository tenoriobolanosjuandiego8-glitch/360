"""Reglas de negocio de alimentación: cada registro descuenta del inventario, y anular lo devuelve."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import Finca
from apps.ganaderia.models import Animal
from apps.inventario import servicios as inventario
from apps.inventario.models import MovimientoInventario

from .models import RegistroAlimentacion


@transaction.atomic
def registrar_alimentacion(*, formulario, membresia, solicitud=None):
    if not membresia.tiene_permiso("alimentacion.administrar"):
        raise PermissionDenied
    d = formulario.cleaned_data
    if not Finca.objects.para_membresia(membresia).filter(pk=d["finca"].pk, estado=Finca.Estado.ACTIVA).exists():
        raise PermissionDenied
    registro = formulario.instance
    registro.empresa = membresia.empresa
    registro.registrado_por = membresia.usuario
    if registro.animales_atendidos is None:
        animales = Animal.objects.para_membresia(membresia).filter(finca=d["finca"], estado=Animal.Estado.ACTIVO)
        if d.get("lote"):
            animales = animales.filter(lote=d["lote"])
        registro.animales_atendidos = animales.count()
    destino = d["lote"].nombre if d.get("lote") else "toda la finca"
    # Primero se descuenta (puede fallar por falta de existencia); si falla, no se guarda nada.
    registro.movimiento = inventario.aplicar_movimiento(
        producto=d["producto"], membresia=membresia, tipo=MovimientoInventario.Tipo.SALIDA,
        cantidad=d["cantidad"], fecha=d["fecha"], detalle=f"Alimentación: {destino}", solicitud=solicitud,
    )
    registro.save()
    registrar_accion(
        accion="alimentacion.creado", modulo="alimentacion", usuario=membresia.usuario, empresa=membresia.empresa,
        instancia=registro, resumen=f"Alimentación: {registro.producto.nombre} {registro.cantidad:g}", solicitud=solicitud,
    )
    return registro


@transaction.atomic
def anular_alimentacion(*, registro, membresia, solicitud=None):
    """Marca el registro como anulado y devuelve lo descontado al inventario."""
    if not membresia.tiene_permiso("alimentacion.administrar"):
        raise PermissionDenied
    if not RegistroAlimentacion.objects.para_membresia(membresia).filter(pk=registro.pk).exists():
        raise PermissionDenied
    registro = RegistroAlimentacion.objects.select_for_update().select_related("producto").get(pk=registro.pk)
    if registro.anulado:
        raise ValidationError("Este registro ya está anulado.")
    inventario.aplicar_movimiento(
        producto=registro.producto, membresia=membresia, tipo=MovimientoInventario.Tipo.ENTRADA,
        cantidad=registro.cantidad, fecha=registro.fecha, detalle="Anulación de alimentación", solicitud=solicitud,
    )
    registro.anulado = True
    registro.save(update_fields=["anulado", "actualizado_en"])
    registrar_accion(
        accion="alimentacion.anulado", modulo="alimentacion", usuario=membresia.usuario, empresa=membresia.empresa,
        instancia=registro, resumen=f"Alimentación anulada: {registro.producto.nombre}", solicitud=solicitud,
    )
    return registro
