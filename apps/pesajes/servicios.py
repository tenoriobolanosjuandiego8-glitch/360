"""Cálculos de peso: diferencia, ganancia diaria (GDP) y puntos de la gráfica."""
from decimal import Decimal

from .models import Pesaje


def historial_de_animal(animal):
    """Pesajes del animal de más antiguo a más reciente, con diferencia y GDP (g/día) frente al anterior."""
    filas, anterior = [], None
    for pesaje in Pesaje.objects.filter(animal=animal, empresa_id=animal.empresa_id).order_by("fecha", "id"):
        fila = {"pesaje": pesaje, "diferencia": None, "dias": None, "gdp": None}
        if anterior is not None:
            dias = (pesaje.fecha - anterior.fecha).days
            if dias > 0:
                diferencia = pesaje.peso_kg - anterior.peso_kg
                fila.update(diferencia=diferencia, dias=dias, gdp=(diferencia / dias * 1000).quantize(Decimal("1")))
        filas.append(fila)
        anterior = pesaje
    return filas


def resumen_de_ganancia(filas):
    """Ganancia total y GDP promedio entre el primer y el último pesaje; ``None`` si hay menos de dos."""
    if len(filas) < 2:
        return None
    primero, ultimo = filas[0]["pesaje"], filas[-1]["pesaje"]
    dias = (ultimo.fecha - primero.fecha).days
    if dias <= 0:
        return None
    total = ultimo.peso_kg - primero.peso_kg
    return {"total": total, "dias": dias, "gdp": (total / dias * 1000).quantize(Decimal("1"))}


def puntos_de_grafica(filas, ancho=640, alto=180, margen=28):
    """Coordenadas para dibujar la línea de peso en un SVG. ``None`` si hay menos de dos pesajes."""
    if len(filas) < 2:
        return None
    pesos = [float(f["pesaje"].peso_kg) for f in filas]
    ordinales = [f["pesaje"].fecha.toordinal() for f in filas]
    minimo, maximo = min(pesos), max(pesos)
    rango_y = (maximo - minimo) or 1.0
    rango_x = (ordinales[-1] - ordinales[0]) or 1
    puntos = []
    for fila, peso, ordinal in zip(filas, pesos, ordinales):
        x = margen + (ordinal - ordinales[0]) / rango_x * (ancho - 2 * margen)
        y = alto - margen - (peso - minimo) / rango_y * (alto - 2 * margen)
        puntos.append({"x": round(x, 1), "y": round(y, 1), "peso": fila["pesaje"].peso_kg, "fecha": fila["pesaje"].fecha})
    return {
        "ancho": ancho, "alto": alto, "puntos": puntos,
        "linea": " ".join(f"{p['x']},{p['y']}" for p in puntos),
        "minimo": minimo, "maximo": maximo,
    }
