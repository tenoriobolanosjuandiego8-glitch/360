"""Datos del panel de inicio. Cada bloque solo se arma si la persona tiene el permiso del módulo,
y todo sale de consultas ``para_membresia`` (empresa y fincas asignadas)."""
from datetime import timedelta

from django.db.models import Count, Exists, OuterRef
from django.utils import timezone

from apps.alertas.models import Alerta
from apps.finanzas import servicios as servicios_finanzas
from apps.ganaderia.models import Animal
from apps.inventario.models import Producto
from apps.produccion.servicios import resumen_de_produccion
from apps.reproduccion.estado import ETIQUETAS
from apps.reproduccion.servicios import estados_de_hembras
from apps.sanidad.models import EventoSanitario
from apps.tareas.models import Tarea


def _grafica(tipo, etiquetas, series):
    """Estructura que entiende static/js/panel.js (Chart.js)."""
    return {"tipo": tipo, "etiquetas": etiquetas, "series": [{"nombre": n, "valores": [float(v) for v in vs]} for n, vs in series]}


def _animales(membresia, hoy):
    activos = Animal.objects.para_membresia(membresia).filter(estado=Animal.Estado.ACTIVO)
    por_finca = list(activos.values("finca__nombre").annotate(n=Count("id")).order_by("-n")[:8])
    por_sexo = {f["sexo"]: f["n"] for f in activos.values("sexo").annotate(n=Count("id"))}
    return {
        "total": activos.count(),
        "hembras": por_sexo.get("hembra", 0), "machos": por_sexo.get("macho", 0),
        "grafica": _grafica("bar", [f["finca__nombre"] for f in por_finca], [("Animales", [f["n"] for f in por_finca])]) if por_finca else None,
    }


def _produccion(membresia, hoy):
    resumen = resumen_de_produccion(membresia, 14)
    return {
        "total": resumen["total"], "promedio": resumen["promedio_diario"], "hay_datos": bool(resumen["dias_con_datos"]),
        "grafica": _grafica("line", [f"{d:%d/%m}" for d, _ in resumen["serie"]], [("Litros", [v for _, v in resumen["serie"]])])
        if resumen["dias_con_datos"] else None,
    }


def _sanidad(membresia, hoy):
    posteriores = EventoSanitario.objects.filter(animal=OuterRef("animal"), tipo=OuterRef("tipo"), fecha__gt=OuterRef("fecha"))
    pendientes = (
        EventoSanitario.objects.para_membresia(membresia)
        .filter(proxima_fecha__isnull=False, proxima_fecha__lte=hoy + timedelta(days=14), animal__estado=Animal.Estado.ACTIVO)
        .annotate(ya_repetido=Exists(posteriores)).filter(ya_repetido=False)
    )
    vencidas = pendientes.filter(proxima_fecha__lt=hoy).count()
    proximas = pendientes.filter(proxima_fecha__gte=hoy).count()
    en_retiro = set()
    for e in EventoSanitario.objects.para_membresia(membresia).filter(
        periodo_retiro_dias__gt=0, fecha__gte=hoy - timedelta(days=366), fecha__lte=hoy, animal__estado=Animal.Estado.ACTIVO
    ):
        if e.fin_de_retiro >= hoy:
            en_retiro.add(e.animal_id)
    return {"vencidas": vencidas, "proximas": proximas, "en_retiro": len(en_retiro)}


def _reproduccion(membresia, hoy):
    filas = estados_de_hembras(membresia)
    cuenta = {}
    for _, estado in filas:
        cuenta[estado.codigo] = cuenta.get(estado.codigo, 0) + 1
    proximos = sorted(
        ((h, e) for h, e in filas if e.codigo == "gestante" and e.dias_para_parto is not None and -10 <= e.dias_para_parto <= 30),
        key=lambda par: par[1].dias_para_parto,
    )[:5]
    codigos = [c for c in ETIQUETAS if cuenta.get(c)]
    return {
        "total": len(filas), "gestantes": cuenta.get("gestante", 0), "proximos_partos": proximos,
        "grafica": _grafica("doughnut", [ETIQUETAS[c] for c in codigos], [("Hembras", [cuenta[c] for c in codigos])]) if codigos else None,
    }


def _inventario(membresia, hoy):
    productos = Producto.objects.para_membresia(membresia).filter(activo=True, stock_minimo__gt=0).select_related("finca")
    bajos = [p for p in productos if p.bajo_minimo]
    return {"cantidad": len(bajos), "ejemplos": bajos[:5]}


def _finanzas(membresia, hoy):
    resumen = servicios_finanzas.resumen_financiero(membresia, hoy.year, hoy.month)
    serie = resumen["serie"]
    hay = any(f["ingresos"] or f["gastos"] for f in serie)
    return {
        "ingresos": resumen["ingresos"], "gastos": resumen["gastos"], "balance": resumen["balance"],
        "grafica": _grafica(
            "bar", [f"{f['mes']:02d}/{str(f['anio'])[2:]}" for f in serie],
            [("Ingresos", [f["ingresos"] for f in serie]), ("Gastos", [f["gastos"] for f in serie])],
        ) if hay else None,
    }


def _tareas(membresia, hoy):
    abiertas = Tarea.objects.para_membresia(membresia).filter(estado__in=[Tarea.Estado.PENDIENTE, Tarea.Estado.EN_CURSO])
    return {
        "abiertas": abiertas.count(), "vencidas": abiertas.filter(fecha_limite__lt=hoy).count(),
        "mias": abiertas.filter(asignada_a=membresia).count(),
    }


def _alertas(membresia, hoy):
    activas = Alerta.objects.para_membresia(membresia).filter(estado=Alerta.Estado.ACTIVA)
    urgentes = activas.filter(severidad=Alerta.Severidad.URGENTE)
    recientes = list(urgentes.order_by("fecha_referencia")[:5])
    for alerta in recientes:
        alerta.enlace = alerta.url(membresia.empresa.slug)
    return {"total": activas.count(), "urgentes": urgentes.count(), "recientes": recientes}


BLOQUES = (
    ("alertas", "empresa.ver", _alertas),
    ("animales", "animales.ver", _animales),
    ("produccion", "produccion.ver", _produccion),
    ("reproduccion", "reproduccion.ver", _reproduccion),
    ("sanidad", "salud.ver", _sanidad),
    ("inventario", "inventario.ver", _inventario),
    ("finanzas", "finanzas.ver", _finanzas),
    ("tareas", "tareas.ver", _tareas),
)


def datos_del_panel(membresia, hoy=None):
    """Diccionario ``{bloque: datos}`` solo con los bloques que el rol puede ver."""
    hoy = hoy or timezone.localdate()
    permisos = membresia.permisos
    return {nombre: funcion(membresia, hoy) for nombre, permiso, funcion in BLOQUES if permiso in permisos}
