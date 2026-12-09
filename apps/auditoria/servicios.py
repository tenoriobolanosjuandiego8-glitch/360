from .models import RegistroAuditoria


def registrar_accion(*, accion, modulo, usuario=None, empresa=None, instancia=None,
                     resumen="", cambios=None, solicitud=None):
    """Registra una operación. ``cambios`` debe ser serializable a JSON y nunca incluir secretos."""
    ip = solicitud.META.get("REMOTE_ADDR") if solicitud is not None else None
    return RegistroAuditoria.objects.create(
        empresa=empresa,
        usuario=usuario,
        accion=accion,
        modulo=modulo,
        tipo_objeto=instancia.__class__.__name__ if instancia is not None else "",
        id_objeto=str(instancia.pk) if instancia is not None and instancia.pk is not None else "",
        resumen=resumen[:255],
        cambios=cambios or {},
        direccion_ip=ip,
    )
