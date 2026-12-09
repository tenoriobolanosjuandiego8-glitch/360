"""Ayudas para exportar datos a CSV."""


def neutralizar_formula(valor):
    """Evita que Excel interprete un texto como fórmula (inyección en CSV)."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto
