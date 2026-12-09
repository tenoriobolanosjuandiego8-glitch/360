"""Límite de intentos de ingreso fallidos, por correo y por dirección IP.

Usa la caché de Django. En producción con varios procesos configura una caché compartida
(Redis o Memcached); con la caché local por proceso el límite es solo aproximado.
"""
from django.conf import settings
from django.core.cache import cache

MAXIMO_INTENTOS = 5
VENTANA_SEGUNDOS = 15 * 60


def _claves(solicitud, correo):
    ip = solicitud.META.get("REMOTE_ADDR", "")
    if getattr(settings, "CONFIAR_EN_PROXY", False):  # detrás de un proxy, REMOTE_ADDR sería siempre el del proxy
        reenviada = solicitud.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = reenviada.split(",")[0].strip() or ip
    return [f"ingreso:ip:{ip}", f"ingreso:correo:{(correo or '').strip().lower()}"]


def esta_bloqueado(solicitud, correo):
    return any(cache.get(c, 0) >= MAXIMO_INTENTOS for c in _claves(solicitud, correo))


def registrar_fallo(solicitud, correo):
    for clave in _claves(solicitud, correo):
        cache.add(clave, 0, VENTANA_SEGUNDOS)
        try:
            cache.incr(clave)
        except ValueError:
            cache.set(clave, 1, VENTANA_SEGUNDOS)


def limpiar(solicitud, correo):
    cache.delete(_claves(solicitud, correo)[1])
