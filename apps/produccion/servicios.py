"""Totales de producción de leche."""
from datetime import timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from .models import ProduccionLeche


def resumen_de_produccion(membresia, dias=30):
    """Litros por día y por vaca en los últimos ``dias`` días, dentro del alcance de ``membresia``."""
    hoy = timezone.localdate()
    desde = hoy - timedelta(days=dias - 1)
    registros = ProduccionLeche.objects.para_membresia(membresia).filter(fecha__gte=desde, fecha__lte=hoy)

    por_dia = {f["fecha"]: f["total"] for f in registros.values("fecha").annotate(total=Sum("litros"))}
    serie = [(desde + timedelta(days=i), por_dia.get(desde + timedelta(days=i), 0)) for i in range(dias)]
    total = sum(v for _, v in serie)
    dias_con_datos = sum(1 for _, v in serie if v)

    por_vaca = list(
        registros.values("animal_id", "animal__numero_arete", "animal__nombre")
        .annotate(total=Sum("litros"), dias=Count("fecha", distinct=True))
        .order_by("-total")[:10]
    )
    for fila in por_vaca:
        fila["promedio"] = round(fila["total"] / fila["dias"], 1) if fila["dias"] else 0
    return {
        "serie": serie, "total": total, "dias_con_datos": dias_con_datos,
        "promedio_diario": round(total / dias_con_datos, 1) if dias_con_datos else 0,
        "vacas": por_vaca, "desde": desde, "hasta": hoy,
    }


def barras_de_grafica(serie, ancho=640, alto=170, margen=24):
    """Barras para un SVG: una por día. ``None`` si no hay litros registrados."""
    maximo = max((float(v) for _, v in serie), default=0)
    if not maximo:
        return None
    paso = (ancho - 2 * margen) / len(serie)
    barras = []
    for i, (dia, litros) in enumerate(serie):
        altura = float(litros) / maximo * (alto - 2 * margen)
        barras.append({
            "x": round(margen + i * paso + paso * 0.12, 1), "ancho": round(paso * 0.76, 1),
            "y": round(alto - margen - altura, 1), "alto": round(altura, 1), "fecha": dia, "litros": litros,
        })
    return {"ancho": ancho, "alto": alto, "barras": barras, "maximo": maximo}
