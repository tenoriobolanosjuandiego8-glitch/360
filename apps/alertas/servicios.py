"""Generación de alertas. Se ejecuta con ``python manage.py generar_alertas`` (cron) o desde la pantalla."""
from datetime import timedelta

from django.db import transaction
from django.db.models import Exists, OuterRef

from apps.empresas.models import Empresa
from apps.ganaderia.models import Animal
from apps.inventario.models import Producto
from apps.reproduccion.servicios import estados_de_hembras_de_empresa
from apps.sanidad.models import EventoSanitario
from apps.tareas.models import Tarea

from .models import Alerta

Tipo, Severidad, Estado = Alerta.Tipo, Alerta.Severidad, Alerta.Estado

DIAS_AVISO_TAREA = 3
DIAS_AVISO_SANIDAD = 7
DIAS_AVISO_PARTO = 15
DIAS_PARA_DIAGNOSTICO = 45


def _candidata(*, tipo, clave, severidad, titulo, detalle, permiso, finca=None, enlace="", pk=None, fecha=None):
    return {
        "tipo": tipo, "clave": clave, "severidad": severidad, "titulo": titulo[:150], "detalle": detalle[:250],
        "permiso": permiso, "finca": finca, "enlace_nombre": enlace, "enlace_pk": pk, "fecha_referencia": fecha,
    }


def _de_tareas(empresa, hoy):
    abiertas = Tarea.objects.filter(
        empresa=empresa, estado__in=[Tarea.Estado.PENDIENTE, Tarea.Estado.EN_CURSO],
        fecha_limite__isnull=False, fecha_limite__lte=hoy + timedelta(days=DIAS_AVISO_TAREA),
    ).select_related("finca", "asignada_a__usuario")
    for t in abiertas:
        responsable = f" · {t.asignada_a.usuario.nombre_completo}" if t.asignada_a_id else ""
        if t.fecha_limite < hoy:
            yield _candidata(
                tipo=Tipo.TAREA_VENCIDA, clave=f"tarea_vencida:{t.pk}", severidad=Severidad.URGENTE,
                titulo=f"Tarea vencida: {t.titulo}", detalle=f"Venció el {t.fecha_limite:%d/%m/%Y}{responsable}",
                permiso="tareas.ver", finca=t.finca, enlace="tareas:lista", fecha=t.fecha_limite,
            )
        else:
            yield _candidata(
                tipo=Tipo.TAREA_PROXIMA, clave=f"tarea_proxima:{t.pk}", severidad=Severidad.AVISO,
                titulo=f"Tarea por vencer: {t.titulo}", detalle=f"Vence el {t.fecha_limite:%d/%m/%Y}{responsable}",
                permiso="tareas.ver", finca=t.finca, enlace="tareas:lista", fecha=t.fecha_limite,
            )


def _de_sanidad(empresa, hoy):
    posteriores = EventoSanitario.objects.filter(
        animal=OuterRef("animal"), tipo=OuterRef("tipo"), fecha__gt=OuterRef("fecha")
    )
    pendientes = (
        EventoSanitario.objects.filter(
            empresa=empresa, proxima_fecha__isnull=False, proxima_fecha__lte=hoy + timedelta(days=DIAS_AVISO_SANIDAD),
            animal__estado=Animal.Estado.ACTIVO,
        )
        .annotate(ya_repetido=Exists(posteriores)).filter(ya_repetido=False)
        .select_related("animal__finca")
    )
    for e in pendientes:
        vencido = e.proxima_fecha < hoy
        yield _candidata(
            tipo=Tipo.SANIDAD_PENDIENTE, clave=f"sanidad:{e.pk}",
            severidad=Severidad.URGENTE if vencido else Severidad.AVISO,
            titulo=f"{e.get_tipo_display()} pendiente: animal {e.animal.numero_arete}",
            detalle=f"{'Estaba programada' if vencido else 'Programada'} para el {e.proxima_fecha:%d/%m/%Y}"
                    + (f" · {e.producto}" if e.producto else ""),
            permiso="salud.ver", finca=e.animal.finca, enlace="ganaderia:detalle", pk=e.animal_id, fecha=e.proxima_fecha,
        )
    recientes = EventoSanitario.objects.filter(
        empresa=empresa, periodo_retiro_dias__gt=0, fecha__gte=hoy - timedelta(days=366), fecha__lte=hoy,
        animal__estado=Animal.Estado.ACTIVO,
    ).select_related("animal__finca")
    for e in recientes:
        fin = e.fin_de_retiro
        if fin >= hoy:
            yield _candidata(
                tipo=Tipo.EN_RETIRO, clave=f"retiro:{e.pk}", severidad=Severidad.INFO,
                titulo=f"Animal {e.animal.numero_arete} en retiro", detalle=f"No vender leche ni carne hasta el {fin:%d/%m/%Y}",
                permiso="salud.ver", finca=e.animal.finca, enlace="ganaderia:detalle", pk=e.animal_id, fecha=fin,
            )


def _de_reproduccion(empresa, hoy):
    for hembra, estado in estados_de_hembras_de_empresa(empresa):
        if estado.codigo == "gestante" and estado.dias_para_parto is not None and -DIAS_AVISO_PARTO <= estado.dias_para_parto <= DIAS_AVISO_PARTO:
            dias = estado.dias_para_parto
            cuando = f"en {dias} días" if dias > 0 else ("hoy" if dias == 0 else f"hace {-dias} días")
            yield _candidata(
                tipo=Tipo.PARTO_PROXIMO, clave=f"parto:{hembra.pk}", severidad=Severidad.AVISO,
                titulo=f"Parto probable {cuando}: {hembra.numero_arete}",
                detalle=f"Fecha probable: {estado.fecha_probable_parto:%d/%m/%Y}",
                permiso="reproduccion.ver", finca=hembra.finca, enlace="ganaderia:detalle", pk=hembra.pk,
                fecha=estado.fecha_probable_parto,
            )
        elif estado.codigo == "servida" and estado.fecha_servicio and (hoy - estado.fecha_servicio).days >= DIAS_PARA_DIAGNOSTICO:
            yield _candidata(
                tipo=Tipo.SIN_DIAGNOSTICO, clave=f"diagnostico:{hembra.pk}", severidad=Severidad.AVISO,
                titulo=f"Falta diagnóstico de gestación: {hembra.numero_arete}",
                detalle=f"Servida el {estado.fecha_servicio:%d/%m/%Y}",
                permiso="reproduccion.ver", finca=hembra.finca, enlace="ganaderia:detalle", pk=hembra.pk,
                fecha=estado.fecha_servicio,
            )


def _de_inventario(empresa, hoy):
    for p in Producto.objects.filter(empresa=empresa, activo=True, stock_minimo__gt=0).select_related("finca"):
        if p.bajo_minimo:
            yield _candidata(
                tipo=Tipo.STOCK_BAJO, clave=f"stock:{p.pk}", severidad=Severidad.AVISO,
                titulo=f"Queda poco: {p.nombre}",
                detalle=f"{p.cantidad_actual:g} {p.get_unidad_display().lower()} en {p.finca.nombre} (mínimo {p.stock_minimo:g})",
                permiso="inventario.ver", finca=p.finca, enlace="inventario:detalle", pk=p.pk,
            )


DETECTORES = (_de_tareas, _de_sanidad, _de_reproduccion, _de_inventario)


@transaction.atomic
def generar_alertas(empresa, hoy=None):
    """Sincroniza las alertas de ``empresa`` con sus datos actuales.

    - Causa nueva: se crea la alerta.
    - Causa que sigue: se actualiza el texto; una descartada sigue descartada.
    - Causa que reaparece tras resolverse: vuelve a activarse.
    - Causa que desapareció: la alerta queda resuelta.
    """
    from django.utils import timezone
    hoy = hoy or timezone.localdate()
    candidatas = {}
    for detector in DETECTORES:
        for candidata in detector(empresa, hoy):
            candidatas[candidata["clave"]] = candidata
    existentes = {a.clave: a for a in Alerta.objects.filter(empresa=empresa)}
    cuenta = {"creadas": 0, "actualizadas": 0, "resueltas": 0}
    for clave, datos in candidatas.items():
        alerta = existentes.get(clave)
        if alerta is None:
            Alerta.objects.create(empresa=empresa, **datos)
            cuenta["creadas"] += 1
            continue
        for campo, valor in datos.items():
            setattr(alerta, campo, valor)
        if alerta.estado == Estado.RESUELTA:
            alerta.estado = Estado.ACTIVA
            alerta.descartada_por = None
        alerta.save()
        cuenta["actualizadas"] += 1
    for clave, alerta in existentes.items():
        if clave not in candidatas and alerta.estado != Estado.RESUELTA:
            alerta.estado = Estado.RESUELTA
            alerta.save(update_fields=["estado", "actualizado_en"])
            cuenta["resueltas"] += 1
    return cuenta


def generar_para_todas_las_empresas():
    return {e.slug: generar_alertas(e) for e in Empresa.objects.filter(activa=True)}
