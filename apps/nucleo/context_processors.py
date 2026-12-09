def empresa_activa(request):
    membresia = getattr(request, "membresia", None)
    return {
        "empresa": membresia.empresa if membresia else None,
        "membresia": membresia,
        "permisos_empresa": membresia.permisos if membresia else frozenset(),
        "alertas_activas": _contar_alertas(membresia),
    }


def _contar_alertas(membresia):
    """Alertas activas que esta persona puede ver (para el contador del menú)."""
    if membresia is None:
        return 0
    from apps.alertas.models import Alerta

    return Alerta.objects.para_membresia(membresia).filter(estado=Alerta.Estado.ACTIVA).count()
