from django.conf import settings
from django.db import models

from apps.nucleo.models import ModeloDeEmpresa


class Puntaje(ModeloDeEmpresa):
    """Una partida terminada de «Lluvia de leche». El ranking es por empresa: nadie ve puntajes de otra."""

    MAXIMO_PUNTOS = 20000  # tope razonable para descartar valores absurdos enviados a mano

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="puntajes_juego", verbose_name="jugador")
    puntos = models.PositiveIntegerField("puntos")
    nivel = models.PositiveSmallIntegerField("nivel alcanzado", default=1)

    class Meta:
        verbose_name = "puntaje"
        verbose_name_plural = "puntajes"
        ordering = ["-puntos", "creado_en"]
        indexes = [models.Index(fields=["empresa", "-puntos"], name="juego_puntaje_ranking")]

    def __str__(self):
        return f"{self.usuario}: {self.puntos}"


class Partida(ModeloDeEmpresa):
    """Progreso guardado de «Mi hacienda» (una por persona y empresa)."""

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="partidas_hacienda", verbose_name="jugador")
    estado = models.JSONField("estado del juego", default=dict)
    patrimonio = models.PositiveBigIntegerField("pesos ganados en total", default=0)
    actualizado_en = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        verbose_name = "partida de hacienda"
        verbose_name_plural = "partidas de hacienda"
        constraints = [models.UniqueConstraint(fields=["empresa", "usuario"], name="juego_una_partida_por_persona")]
        indexes = [models.Index(fields=["empresa", "-patrimonio"], name="juego_partida_ranking")]

    def __str__(self):
        return f"{self.usuario}: ${self.patrimonio}"
