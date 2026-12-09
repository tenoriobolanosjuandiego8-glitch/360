"""Lógica de negocio de empresas, membresías e invitaciones.

Las vistas llaman a estas funciones; todas validan permisos y reglas en el servidor.
"""
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import AccesoFinca, FincaDeInvitacion

from .models import Empresa, Invitacion, Membresia
from .roles import ROLES_CON_TODAS_LAS_FINCAS, Rol

ALFABETO_CODIGO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin 0/O/1/I para evitar confusiones
INVITACION_NO_VALIDA = "La invitación no es válida o ya no está disponible."


def _codigo_nuevo():
    for _ in range(20):
        codigo = "".join(secrets.choice(ALFABETO_CODIGO) for _ in range(8))
        if not Invitacion.objects.filter(codigo=codigo).exists():
            return codigo
    raise RuntimeError("No se pudo generar un código de invitación único.")


def _exigir(membresia, empresa, permiso):
    if membresia.empresa_id != empresa.id or not membresia.tiene_permiso(permiso):
        raise PermissionDenied


def roles_asignables(membresia):
    """Roles que ``membresia`` puede otorgar. Nadie otorga «Propietario» (ver transferir_propiedad)."""
    if not membresia.tiene_permiso("miembros.administrar"):
        return []
    roles = [r for r in Rol.values if r != Rol.PROPIETARIO]
    if membresia.rol != Rol.PROPIETARIO:
        roles = [r for r in roles if r != Rol.ADMINISTRADOR]
    return roles


def _validar_fincas(empresa, fincas):
    fincas = list(fincas)
    for finca in fincas:
        if finca.empresa_id != empresa.id:
            raise ValidationError("Una de las fincas no pertenece a la empresa.")
    return fincas


# ---------------------------------------------------------------- empresas

@transaction.atomic
def crear_empresa(*, usuario, nombre, solicitud=None, **extra):
    """Crea la empresa y convierte a ``usuario`` en su Propietario."""
    empresa = Empresa.objects.create(nombre=nombre, creada_por=usuario, **extra)
    Membresia.objects.create(usuario=usuario, empresa=empresa, rol=Rol.PROPIETARIO)
    registrar_accion(
        accion="empresa.creada", modulo="empresas", usuario=usuario, empresa=empresa,
        instancia=empresa, resumen=f"Empresa creada: {empresa.nombre}", solicitud=solicitud,
    )
    return empresa


# ------------------------------------------------------------- invitaciones

@transaction.atomic
def crear_invitacion(*, empresa, por_membresia, correo, rol, fincas=(), solicitud=None):
    _exigir(por_membresia, empresa, "miembros.administrar")
    if rol == Rol.PROPIETARIO:
        raise ValidationError("Una invitación no puede otorgar la propiedad. Usa la transferencia de propiedad.")
    if rol not in Rol.values:
        raise ValidationError("Rol no válido.")
    if rol not in roles_asignables(por_membresia):
        raise PermissionDenied

    correo = (correo or "").strip().lower()
    validate_email(correo)

    if Membresia.objects.filter(
        empresa=empresa, usuario__correo__iexact=correo, estado=Membresia.Estado.ACTIVA
    ).exists():
        raise ValidationError("Esa persona ya pertenece a la empresa.")
    if Invitacion.objects.filter(
        empresa=empresa, correo__iexact=correo, estado=Invitacion.Estado.PENDIENTE,
        vence_en__gt=timezone.now(),
    ).exists():
        raise ValidationError("Ya hay una invitación pendiente para ese correo.")

    fincas = _validar_fincas(empresa, fincas)

    invitacion = Invitacion.objects.create(
        empresa=empresa,
        correo=correo,
        rol=rol,
        codigo=_codigo_nuevo(),
        token=secrets.token_urlsafe(32),
        vence_en=timezone.now() + timedelta(days=settings.DIAS_VIGENCIA_INVITACION),
        invitada_por=por_membresia.usuario,
    )
    if rol not in ROLES_CON_TODAS_LAS_FINCAS:
        for finca in fincas:
            FincaDeInvitacion.objects.create(invitacion=invitacion, finca=finca)

    registrar_accion(
        accion="invitacion.creada", modulo="empresas", usuario=por_membresia.usuario,
        empresa=empresa, instancia=invitacion,
        resumen=f"Invitación para {correo} como {rol}", solicitud=solicitud,
    )
    return invitacion


def enviar_correo_de_invitacion(invitacion, url_enlace):
    """Envía el correo de invitación (en desarrollo se imprime en la consola)."""
    cuerpo = (
        f"Hola,\n\n"
        f"{invitacion.invitada_por.nombre_completo} te invitó a unirte a «{invitacion.empresa.nombre}» "
        f"en Ganadero 360 con el rol de {invitacion.get_rol_display()}.\n\n"
        f"Para aceptar, abre este enlace con la cuenta de {invitacion.correo}:\n{url_enlace}\n\n"
        f"También puedes entrar a «Unirme a una empresa» y escribir este código: {invitacion.codigo}\n\n"
        f"La invitación vence el {invitacion.vence_en:%d/%m/%Y}.\n"
    )
    return send_mail(
        f"Te invitaron a {invitacion.empresa.nombre} en Ganadero 360",
        cuerpo,
        None,
        [invitacion.correo],
    )


@transaction.atomic
def revocar_invitacion(*, invitacion, por_membresia, solicitud=None):
    _exigir(por_membresia, invitacion.empresa, "miembros.administrar")
    if invitacion.estado != Invitacion.Estado.PENDIENTE:
        raise ValidationError("Solo se pueden revocar invitaciones pendientes.")
    invitacion.estado = Invitacion.Estado.REVOCADA
    invitacion.save(update_fields=["estado", "actualizado_en"])
    registrar_accion(
        accion="invitacion.revocada", modulo="empresas", usuario=por_membresia.usuario,
        empresa=invitacion.empresa, instancia=invitacion, solicitud=solicitud,
    )
    return invitacion


def _buscar_invitacion_para(usuario, codigo, token):
    consulta = Invitacion.objects.select_for_update(of=("self",)).select_related("empresa")
    invitacion = None
    if codigo:
        invitacion = consulta.filter(codigo=codigo.strip().upper()).first()
    elif token:
        invitacion = consulta.filter(token=token).first()
    if (
        invitacion is None
        or not invitacion.es_utilizable
        or invitacion.rol == Rol.PROPIETARIO
        or invitacion.correo.lower() != usuario.correo.lower()
        or not invitacion.empresa.activa
    ):
        # Mismo mensaje para todos los fallos: no revela si un código existe.
        raise ValidationError(INVITACION_NO_VALIDA)
    return invitacion


@transaction.atomic
def aceptar_invitacion(*, usuario, codigo=None, token=None, solicitud=None):
    """Acepta una invitación. El correo de la cuenta debe coincidir con el invitado."""
    invitacion = _buscar_invitacion_para(usuario, codigo, token)

    membresia = Membresia.objects.select_for_update().filter(
        usuario=usuario, empresa=invitacion.empresa
    ).first()
    if membresia is not None and membresia.estado == Membresia.Estado.ACTIVA:
        raise ValidationError("Ya perteneces a esta empresa.")

    if membresia is None:
        membresia = Membresia.objects.create(
            usuario=usuario, empresa=invitacion.empresa, rol=invitacion.rol
        )
    else:  # reincorporación de alguien retirado o suspendido
        membresia.acceso_fincas.all().delete()
        membresia.rol = invitacion.rol
        membresia.estado = Membresia.Estado.ACTIVA
        membresia.save()

    for otorgada in invitacion.fincas_otorgadas.select_related("finca"):
        AccesoFinca.objects.get_or_create(membresia=membresia, finca=otorgada.finca)

    invitacion.estado = Invitacion.Estado.ACEPTADA
    invitacion.aceptada_por = usuario
    invitacion.aceptada_en = timezone.now()
    invitacion.save(update_fields=["estado", "aceptada_por", "aceptada_en", "actualizado_en"])

    registrar_accion(
        accion="invitacion.aceptada", modulo="empresas", usuario=usuario,
        empresa=invitacion.empresa, instancia=membresia,
        resumen=f"{usuario.correo} se unió como {membresia.rol}", solicitud=solicitud,
    )
    return membresia


@transaction.atomic
def rechazar_invitacion(*, usuario, token, solicitud=None):
    invitacion = _buscar_invitacion_para(usuario, None, token)
    invitacion.estado = Invitacion.Estado.RECHAZADA
    invitacion.save(update_fields=["estado", "actualizado_en"])
    registrar_accion(
        accion="invitacion.rechazada", modulo="empresas", usuario=usuario,
        empresa=invitacion.empresa, instancia=invitacion, solicitud=solicitud,
    )
    return invitacion


# ----------------------------------------------------------------- miembros

@transaction.atomic
def actualizar_miembro(*, membresia, nuevo_rol, fincas, por_membresia, solicitud=None):
    """Cambia el rol y las fincas de un miembro, aplicando las reglas de propiedad."""
    _exigir(por_membresia, membresia.empresa, "miembros.administrar")
    if nuevo_rol not in Rol.values:
        raise ValidationError("Rol no válido.")
    if membresia.pk == por_membresia.pk:
        raise ValidationError("No puedes cambiar tu propio rol ni tus fincas.")
    if membresia.rol == Rol.PROPIETARIO:
        raise ValidationError("El rol del propietario solo cambia mediante la transferencia de propiedad.")
    if nuevo_rol == Rol.PROPIETARIO:
        raise ValidationError("La propiedad solo se otorga mediante la transferencia de propiedad.")
    if Rol.ADMINISTRADOR in (membresia.rol, nuevo_rol) and por_membresia.rol != Rol.PROPIETARIO:
        raise PermissionDenied
    if not membresia.esta_activa:
        raise ValidationError("Solo se puede editar a miembros activos.")

    fincas = _validar_fincas(membresia.empresa, fincas)

    rol_anterior = membresia.rol
    membresia.rol = nuevo_rol
    membresia.save(update_fields=["rol", "actualizado_en"])

    membresia.acceso_fincas.all().delete()
    if nuevo_rol not in ROLES_CON_TODAS_LAS_FINCAS:
        for finca in fincas:
            AccesoFinca.objects.create(membresia=membresia, finca=finca)

    registrar_accion(
        accion="membresia.actualizada", modulo="empresas", usuario=por_membresia.usuario,
        empresa=membresia.empresa, instancia=membresia,
        cambios={"rol_anterior": rol_anterior, "rol_nuevo": nuevo_rol, "fincas": [f.pk for f in fincas]},
        solicitud=solicitud,
    )
    return membresia


@transaction.atomic
def retirar_miembro(*, membresia, por_membresia, solicitud=None):
    _exigir(por_membresia, membresia.empresa, "miembros.administrar")
    if membresia.rol == Rol.PROPIETARIO:
        raise ValidationError("No se puede retirar al propietario. Transfiere la propiedad primero.")
    if membresia.pk == por_membresia.pk:
        raise ValidationError("No puedes retirarte a ti mismo.")
    if membresia.rol == Rol.ADMINISTRADOR and por_membresia.rol != Rol.PROPIETARIO:
        raise PermissionDenied

    membresia.estado = Membresia.Estado.RETIRADA
    membresia.save(update_fields=["estado", "actualizado_en"])
    membresia.acceso_fincas.all().delete()
    membresia.fincas_a_cargo.update(responsable=None)
    registrar_accion(
        accion="membresia.retirada", modulo="empresas", usuario=por_membresia.usuario,
        empresa=membresia.empresa, instancia=membresia, solicitud=solicitud,
    )
    return membresia


@transaction.atomic
def transferir_propiedad(*, propietario_actual, nuevo_propietario, solicitud=None):
    """Transfiere la propiedad. Solo la puede iniciar el propietario actual.

    El propietario anterior queda como Administrador; la empresa nunca queda sin propietario.
    """
    bloqueadas = {
        m.pk: m
        for m in Membresia.objects.select_for_update().filter(
            pk__in=[propietario_actual.pk, nuevo_propietario.pk]
        )
    }
    actual = bloqueadas.get(propietario_actual.pk)
    destino = bloqueadas.get(nuevo_propietario.pk)

    if actual is None or destino is None or actual.pk == destino.pk:
        raise ValidationError("Transferencia no válida.")
    if actual.empresa_id != destino.empresa_id:
        raise PermissionDenied
    if actual.rol != Rol.PROPIETARIO or not actual.esta_activa:
        raise PermissionDenied
    if not destino.esta_activa:
        raise ValidationError("El nuevo propietario debe ser un miembro activo.")

    actual.rol = Rol.ADMINISTRADOR
    actual.save(update_fields=["rol", "actualizado_en"])
    destino.rol = Rol.PROPIETARIO
    destino.save(update_fields=["rol", "actualizado_en"])
    destino.acceso_fincas.all().delete()  # el propietario ve todas las fincas

    registrar_accion(
        accion="empresa.propiedad_transferida", modulo="empresas", usuario=actual.usuario,
        empresa=actual.empresa, instancia=destino,
        cambios={"de_usuario": actual.usuario_id, "a_usuario": destino.usuario_id},
        solicitud=solicitud,
    )
    return destino
