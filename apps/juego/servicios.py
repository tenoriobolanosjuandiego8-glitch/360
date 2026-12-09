from django.db.models import Max

from .models import Partida, Puntaje


def ranking(empresa, limite=10):
    """Mejor puntaje de cada jugador de la empresa, de mayor a menor."""
    filas = (
        Puntaje.objects.filter(empresa=empresa)
        .values("usuario_id", "usuario__nombres", "usuario__apellidos")
        .annotate(mejor=Max("puntos"))
        .order_by("-mejor", "usuario__nombres")[:limite]
    )
    return [
        {"usuario_id": f["usuario_id"], "nombre": f"{f['usuario__nombres']} {f['usuario__apellidos']}".strip(), "puntos": f["mejor"]}
        for f in filas
    ]


def mejor_de(empresa, usuario):
    return Puntaje.objects.filter(empresa=empresa, usuario=usuario).aggregate(m=Max("puntos"))["m"] or 0


def guardar_partida(empresa, usuario, puntos, nivel):
    """Guarda la partida y dice si es un récord personal. Los valores se acotan: el cliente no es de fiar."""
    puntos = max(0, min(int(puntos), Puntaje.MAXIMO_PUNTOS))
    nivel = max(1, min(int(nivel), 99))
    anterior = mejor_de(empresa, usuario)
    Puntaje.objects.create(empresa=empresa, usuario=usuario, puntos=puntos, nivel=nivel)
    return {"puntos": puntos, "record": puntos > anterior and puntos > 0, "mejor": max(anterior, puntos)}


# --- Mi hacienda ---------------------------------------------------------------------------------
# El navegador manda el estado completo; aquí solo se acepta una lista cerrada de campos numéricos
# (el cliente no es de fiar) y se limita su tamaño.
CAMPOS_NUMERICOS = {
    "litros", "pesos", "totalGanado", "totalLitros", "vacas", "ordenadores", "balde", "potrero", "veterinario",
    "tanque", "mayordomo", "precioBase", "eventoEn", "t", "autoVenta", "tratamientos",
}
TOPE_PATRIMONIO = 10 ** 12


def limpiar_estado(bruto):
    """Devuelve un estado seguro o ``None`` si lo recibido no es un diccionario razonable."""
    if not isinstance(bruto, dict) or len(bruto) > 60:
        return None
    limpio = {}
    for clave in CAMPOS_NUMERICOS:
        valor = bruto.get(clave, 0)
        if isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor != valor or abs(valor) > 10 ** 15:
            valor = 0
        limpio[clave] = max(0, valor)
    logros = bruto.get("logros", [])
    limpio["logros"] = [x for x in logros if isinstance(x, str) and len(x) <= 30][:40] if isinstance(logros, list) else []
    return limpio


def cargar_partida(empresa, usuario):
    partida = Partida.objects.filter(empresa=empresa, usuario=usuario).first()
    return partida.estado if partida else None


def guardar_hacienda(empresa, usuario, estado):
    patrimonio = max(0, min(int(estado.get("totalGanado", 0)), TOPE_PATRIMONIO))
    Partida.objects.update_or_create(empresa=empresa, usuario=usuario, defaults={"estado": estado, "patrimonio": patrimonio})
    return patrimonio


def ranking_hacienda(empresa, limite=10):
    filas = Partida.objects.filter(empresa=empresa, patrimonio__gt=0).select_related("usuario").order_by("-patrimonio")[:limite]
    return [
        {"usuario_id": f.usuario_id, "nombre": f"{f.usuario.nombres} {f.usuario.apellidos}".strip(), "puntos": f.patrimonio, "vacas": int(f.estado.get("vacas", 0))}
        for f in filas
    ]
