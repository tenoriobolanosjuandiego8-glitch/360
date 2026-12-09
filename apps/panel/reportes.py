"""Reportes tabulares con descarga en CSV. Cada reporte pide el permiso de su módulo además de ``reportes.ver``."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from django.db.models import Count, Q, Sum

from apps.finanzas.models import Transaccion
from apps.ganaderia.models import Animal
from apps.pesajes.models import Pesaje
from apps.produccion.models import ProduccionLeche
from apps.sanidad.models import EventoSanitario


@dataclass(frozen=True)
class Reporte:
    slug: str
    titulo: str
    descripcion: str
    permiso: str
    usa_fechas: bool
    funcion: Callable


def _animales(membresia, desde, hasta, finca):
    consulta = Animal.objects.para_membresia(membresia)
    if finca:
        consulta = consulta.filter(finca=finca)
    filas = consulta.values("finca__nombre", "especie", "sexo").annotate(
        activos=Count("id", filter=Q(estado="activo")), vendidos=Count("id", filter=Q(estado="vendido")),
        muertos=Count("id", filter=Q(estado="muerto")), fuera=Count("id", filter=Q(estado="inactivo")), total=Count("id"),
    ).order_by("finca__nombre", "especie", "sexo")
    columnas = ["Finca", "Especie", "Sexo", "Activos", "Vendidos", "Muertos", "Fuera de la empresa", "Total"]
    datos = [[f["finca__nombre"], dict(Animal._meta.get_field("especie").choices)[f["especie"]],
              dict(Animal.Sexo.choices)[f["sexo"]], f["activos"], f["vendidos"], f["muertos"], f["fuera"], f["total"]] for f in filas]
    totales = ["Total", "", ""] + [sum(r[i] for r in datos) for i in range(3, 8)] if datos else None
    return columnas, datos, totales


def _produccion(membresia, desde, hasta, finca):
    consulta = ProduccionLeche.objects.para_membresia(membresia).filter(fecha__gte=desde, fecha__lte=hasta)
    if finca:
        consulta = consulta.filter(animal__finca=finca)
    filas = consulta.values("animal__numero_arete", "animal__nombre", "animal__finca__nombre").annotate(
        litros=Sum("litros"), dias=Count("fecha", distinct=True)
    ).order_by("-litros")
    columnas = ["Arete", "Nombre", "Finca", "Litros", "Días con ordeño", "Promedio por día"]
    datos = [[f["animal__numero_arete"], f["animal__nombre"], f["animal__finca__nombre"], f["litros"], f["dias"],
              round(f["litros"] / f["dias"], 1)] for f in filas]
    total = sum((r[3] for r in datos), Decimal("0"))
    return columnas, datos, ["Total", "", "", total, "", ""] if datos else None


def _sanidad(membresia, desde, hasta, finca):
    consulta = EventoSanitario.objects.para_membresia(membresia).filter(fecha__gte=desde, fecha__lte=hasta)
    if finca:
        consulta = consulta.filter(animal__finca=finca)
    filas = consulta.values("animal__finca__nombre", "tipo").annotate(
        eventos=Count("id"), animales=Count("animal", distinct=True)
    ).order_by("animal__finca__nombre", "tipo")
    columnas = ["Finca", "Tipo", "Eventos", "Animales atendidos"]
    datos = [[f["animal__finca__nombre"], EventoSanitario.Tipo(f["tipo"]).label, f["eventos"], f["animales"]] for f in filas]
    return columnas, datos, ["Total", "", sum(r[2] for r in datos), ""] if datos else None


def _finanzas(membresia, desde, hasta, finca):
    consulta = Transaccion.objects.para_membresia(membresia).filter(fecha__gte=desde, fecha__lte=hasta)
    if finca:
        consulta = consulta.filter(finca=finca)
    filas = consulta.values("tipo", "categoria").annotate(total=Sum("monto")).order_by("tipo", "-total")
    columnas = ["Tipo", "Categoría", "Total (COP)"]
    datos = [[Transaccion.Tipo(f["tipo"]).label, Transaccion.Categoria(f["categoria"]).label, f["total"]] for f in filas]
    ingresos = sum((r[2] for r in datos if r[0] == "Ingreso"), Decimal("0"))
    gastos = sum((r[2] for r in datos if r[0] == "Gasto"), Decimal("0"))
    return columnas, datos, ["Balance (ingresos − gastos)", "", ingresos - gastos] if datos else None


def _pesajes(membresia, desde, hasta, finca):
    consulta = Pesaje.objects.para_membresia(membresia).filter(fecha__gte=desde, fecha__lte=hasta).select_related("animal__finca")
    if finca:
        consulta = consulta.filter(animal__finca=finca)
    por_animal = {}
    for p in consulta.order_by("animal_id", "fecha"):
        por_animal.setdefault(p.animal_id, []).append(p)
    datos = []
    for pesajes in por_animal.values():
        if len(pesajes) < 2:
            continue
        primero, ultimo = pesajes[0], pesajes[-1]
        dias = (ultimo.fecha - primero.fecha).days
        ganancia = ultimo.peso_kg - primero.peso_kg
        datos.append([
            primero.animal.numero_arete, primero.animal.finca.nombre, primero.peso_kg, ultimo.peso_kg, ganancia, dias,
            round(float(ganancia) / dias * 1000) if dias else 0,
        ])
    datos.sort(key=lambda r: -r[6])
    columnas = ["Arete", "Finca", "Primer peso (kg)", "Último peso (kg)", "Ganancia (kg)", "Días", "Ganancia diaria (g/día)"]
    promedio = round(sum(r[6] for r in datos) / len(datos)) if datos else None
    return columnas, datos, ["Promedio", "", "", "", "", "", promedio] if datos else None


REPORTES = {
    r.slug: r for r in (
        Reporte("animales", "Inventario de animales", "Cuántos animales hay por finca, especie, sexo y estado.", "animales.ver", False, _animales),
        Reporte("produccion", "Producción de leche", "Litros por vaca en el periodo, con el promedio por día.", "produccion.ver", True, _produccion),
        Reporte("sanidad", "Eventos sanitarios", "Cuántos eventos por finca y tipo, y cuántos animales atendidos.", "salud.ver", True, _sanidad),
        Reporte("pesajes", "Ganancia de peso", "Peso inicial, final y ganancia diaria de los animales pesados al menos dos veces.", "pesajes.ver", True, _pesajes),
        Reporte("finanzas", "Ingresos y gastos", "Totales por categoría y balance del periodo.", "finanzas.ver", True, _finanzas),
    )
}


def reportes_disponibles(membresia):
    permisos = membresia.permisos
    if "reportes.ver" not in permisos:
        return []
    return [r for r in REPORTES.values() if r.permiso in permisos]
