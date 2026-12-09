"""Reglas de negocio del inventario: toda variación de existencia pasa por aquí."""
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.auditoria.servicios import registrar_accion

from .models import MovimientoInventario, Producto

Tipo = MovimientoInventario.Tipo


@transaction.atomic
def aplicar_movimiento(*, producto, membresia, tipo, cantidad, fecha, costo_unitario=None, detalle="", solicitud=None):
    """Cambia la existencia del producto y deja el movimiento.

    Comprueba el alcance (empresa y fincas) pero NO el permiso de inventario: lo exige
    quien llama, porque otros módulos (alimentación) descuentan con su propio permiso.
    """
    if not Producto.objects.para_membresia(membresia).filter(pk=producto.pk).exists():
        raise PermissionDenied
    producto = Producto.objects.select_for_update().get(pk=producto.pk)
    cantidad = Decimal(cantidad)

    if not producto.activo:
        raise ValidationError("El producto está inactivo. Actívalo para registrar movimientos.")
    if fecha > timezone.localdate():
        raise ValidationError("La fecha no puede ser futura.")
    if tipo == Tipo.ENTRADA:
        if cantidad <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        nuevo = producto.cantidad_actual + cantidad
    elif tipo == Tipo.SALIDA:
        if cantidad <= 0:
            raise ValidationError("La cantidad debe ser mayor que cero.")
        if cantidad > producto.cantidad_actual:
            raise ValidationError(
                f"No hay suficiente existencia: quedan {producto.cantidad_actual:g} {producto.get_unidad_display().lower()}."
            )
        nuevo = producto.cantidad_actual - cantidad
    elif tipo == Tipo.AJUSTE:
        if cantidad < 0:
            raise ValidationError("La cantidad contada no puede ser negativa.")
        nuevo = cantidad
    else:
        raise ValidationError("Tipo de movimiento no válido.")

    producto.cantidad_actual = nuevo
    producto.save(update_fields=["cantidad_actual", "actualizado_en"])
    movimiento = MovimientoInventario.objects.create(
        empresa=membresia.empresa, producto=producto, tipo=tipo, cantidad=cantidad, fecha=fecha,
        costo_unitario=costo_unitario if tipo == Tipo.ENTRADA else None,
        detalle=(detalle or "")[:200], saldo=nuevo, registrado_por=membresia.usuario,
    )
    registrar_accion(
        accion=f"inventario.{tipo}", modulo="inventario", usuario=membresia.usuario, empresa=membresia.empresa,
        instancia=producto, resumen=f"{movimiento.get_tipo_display()}: {producto.nombre} ({cantidad:g})",
        cambios={"saldo": str(nuevo)}, solicitud=solicitud,
    )
    return movimiento


def registrar_movimiento(*, producto, membresia, **datos):
    if not membresia.tiene_permiso("inventario.administrar"):
        raise PermissionDenied
    return aplicar_movimiento(producto=producto, membresia=membresia, **datos)


@transaction.atomic
def crear_producto(*, formulario, membresia, solicitud=None):
    """Guarda el producto validado; si trae existencia inicial, la deja como un ajuste."""
    if not membresia.tiene_permiso("inventario.administrar"):
        raise PermissionDenied
    formulario.instance.empresa = membresia.empresa
    producto = formulario.save()
    registrar_accion(
        accion="inventario.producto_creado", modulo="inventario", usuario=membresia.usuario,
        empresa=membresia.empresa, instancia=producto, resumen=f"Producto creado: {producto.nombre}", solicitud=solicitud,
    )
    inicial = formulario.cleaned_data.get("existencia_inicial")
    if inicial:
        aplicar_movimiento(
            producto=producto, membresia=membresia, tipo=Tipo.AJUSTE, cantidad=inicial,
            fecha=timezone.localdate(), detalle="Existencia inicial", solicitud=solicitud,
        )
    return producto
