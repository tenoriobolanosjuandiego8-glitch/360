"""Reglas de negocio de finanzas."""
from calendar import monthrange
from datetime import date
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import Finca
from apps.inventario.models import MovimientoInventario

from .models import Transaccion


@transaction.atomic
def guardar_transaccion(*, formulario, membresia, solicitud=None):
    if not membresia.tiene_permiso("finanzas.administrar"):
        raise PermissionDenied
    finca = formulario.cleaned_data.get("finca")
    if finca and not Finca.objects.para_membresia(membresia).filter(pk=finca.pk).exists():
        raise PermissionDenied
    nueva = formulario.instance.pk is None
    formulario.instance.empresa = membresia.empresa
    if nueva:
        formulario.instance.registrado_por = membresia.usuario
    transaccion = formulario.save()
    registrar_accion(
        accion=f"finanzas.{'creada' if nueva else 'actualizada'}", modulo="finanzas", usuario=membresia.usuario,
        empresa=membresia.empresa, instancia=transaccion,
        resumen=f"{transaccion.get_tipo_display()}: {transaccion.descripcion[:80]}",
        cambios={} if nueva else {"campos": sorted(formulario.changed_data)}, solicitud=solicitud,
    )
    return transaccion


def limites_del_mes(anio, mes):
    return date(anio, mes, 1), date(anio, mes, monthrange(anio, mes)[1])


def _sumas(consulta):
    por_tipo = {f["tipo"]: f["total"] for f in consulta.values("tipo").annotate(total=Sum("monto"))}
    return por_tipo.get("ingreso") or Decimal("0"), por_tipo.get("gasto") or Decimal("0")


def resumen_financiero(membresia, anio, mes):
    """Ingresos, gastos y balance del mes, por categoría, y los últimos 6 meses."""
    desde, hasta = limites_del_mes(anio, mes)
    base = Transaccion.objects.para_membresia(membresia)
    ingresos, gastos = _sumas(base.filter(fecha__gte=desde, fecha__lte=hasta))

    por_categoria = {"ingreso": [], "gasto": []}
    filas = base.filter(fecha__gte=desde, fecha__lte=hasta).values("tipo", "categoria").annotate(total=Sum("monto")).order_by("-total")
    for fila in filas:
        por_categoria[fila["tipo"]].append({
            "categoria": Transaccion.Categoria(fila["categoria"]).label, "total": fila["total"],
            "porcentaje": round(float(fila["total"]) / float(ingresos if fila["tipo"] == "ingreso" else gastos) * 100)
            if (ingresos if fila["tipo"] == "ingreso" else gastos) else 0,
        })

    serie = []
    a, m = anio, mes
    for _ in range(6):
        d, h = limites_del_mes(a, m)
        i, g = _sumas(base.filter(fecha__gte=d, fecha__lte=h))
        serie.append({"anio": a, "mes": m, "ingresos": i, "gastos": g})
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    serie.reverse()

    compras = MovimientoInventario.objects.para_membresia(membresia).filter(
        tipo="entrada", fecha__gte=desde, fecha__lte=hasta, costo_unitario__isnull=False
    ).aggregate(total=Sum(ExpressionWrapper(F("cantidad") * F("costo_unitario"), output_field=DecimalField(max_digits=20, decimal_places=2))))["total"] or Decimal("0")
    return {
        "desde": desde, "hasta": hasta, "ingresos": ingresos, "gastos": gastos, "balance": ingresos - gastos,
        "por_categoria": por_categoria, "serie": serie, "compras_de_inventario": compras,
    }


def barras_del_balance(serie, ancho=640, alto=190, margen=26):
    """Dos barras por mes (ingresos y gastos) para dibujar en SVG. ``None`` si todo está en cero."""
    maximo = max((float(max(f["ingresos"], f["gastos"])) for f in serie), default=0)
    if not maximo:
        return None
    paso = (ancho - 2 * margen) / len(serie)
    barras = []
    for i, fila in enumerate(serie):
        x0 = margen + i * paso
        for clave, desplazamiento in (("ingresos", 0.14), ("gastos", 0.5)):
            altura = float(fila[clave]) / maximo * (alto - 2 * margen - 14)
            barras.append({
                "clase": clave, "x": round(x0 + paso * desplazamiento, 1), "ancho": round(paso * 0.34, 1),
                "y": round(alto - margen - altura, 1), "alto": round(altura, 1),
                "mes": fila["mes"], "anio": fila["anio"], "valor": fila[clave],
            })
    etiquetas = [{"x": round(margen + i * paso + paso / 2, 1), "texto": f"{f['mes']:02d}/{str(f['anio'])[2:]}"} for i, f in enumerate(serie)]
    return {"ancho": ancho, "alto": alto, "barras": barras, "etiquetas": etiquetas, "y_etiqueta": alto - 8}
