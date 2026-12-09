from django.core.management.base import BaseCommand, CommandError

from apps.alertas import servicios
from apps.empresas.models import Empresa


class Command(BaseCommand):
    help = (
        "Genera y actualiza las alertas de las empresas activas. Pensado para programarse con cron, "
        "por ejemplo cada hora:  0 * * * *  cd /ruta/al/proyecto && python manage.py generar_alertas"
    )

    def add_arguments(self, parser):
        parser.add_argument("--empresa", help="Slug de una sola empresa (por defecto, todas las activas).")

    def handle(self, *args, **opciones):
        if opciones["empresa"]:
            try:
                empresa = Empresa.objects.get(slug=opciones["empresa"], activa=True)
            except Empresa.DoesNotExist:
                raise CommandError("No existe una empresa activa con ese slug.")
            resultados = {empresa.slug: servicios.generar_alertas(empresa)}
        else:
            resultados = servicios.generar_para_todas_las_empresas()
        for slug, cuenta in resultados.items():
            self.stdout.write(f"{slug}: {cuenta['creadas']} creadas, {cuenta['actualizadas']} actualizadas, {cuenta['resueltas']} resueltas")
        self.stdout.write(self.style.SUCCESS(f"Listo: {len(resultados)} empresa(s) procesadas."))
