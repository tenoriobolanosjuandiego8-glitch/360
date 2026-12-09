"""Carga una empresa de demostración con un usuario por rol. Solo para desarrollo (DEBUG=True)."""
import os
import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.empresas.models import Membresia
from apps.empresas.roles import Rol
from apps.empresas.servicios import crear_empresa
from apps.finanzas.models import Transaccion
from apps.fincas.models import AccesoFinca, Finca
from apps.ganaderia.models import Animal
from apps.inventario.models import Producto
from apps.pesajes.models import Pesaje
from apps.produccion.models import ProduccionLeche
from apps.sanidad.models import EventoSanitario
from apps.tareas.models import Tarea

CLAVE = "Demo-Ganadero-360!"
USUARIOS = [
    ("propietario@demo.test", "Marta", "Rojas", None),
    ("administrador@demo.test", "Andrés", "Cuesta", Rol.ADMINISTRADOR),
    ("mayordomo@demo.test", "Hernán", "Pérez", Rol.MAYORDOMO),
    ("veterinario@demo.test", "Laura", "Mejía", Rol.VETERINARIO),
    ("trabajador@demo.test", "Jhon", "Salcedo", Rol.TRABAJADOR),
    ("financiero@demo.test", "Paula", "Ortiz", Rol.FINANCIERO),
]


class Command(BaseCommand):
    help = "Crea la empresa «Hacienda Demo» con fincas, animales, producción, finanzas y un usuario por rol."

    def add_arguments(self, parser):
        parser.add_argument("--si-no-existe", action="store_true", help="No falla ni repite si la demo ya existe (para despliegues).")

    @transaction.atomic
    def handle(self, *args, **opciones):
        # Fuera de desarrollo solo corre si se permite expresamente (PERMITIR_DEMO=1), p. ej. en una demo pública.
        if not settings.DEBUG and os.environ.get("PERMITIR_DEMO") != "1":
            raise CommandError("Este comando solo se ejecuta con DJANGO_DEBUG=True (o PERMITIR_DEMO=1).")
        Usuario = get_user_model()
        if Usuario.objects.filter(correo="propietario@demo.test").exists():
            if opciones["si_no_existe"]:
                self.stdout.write("La demo ya existe; no se repite.")
                return
            raise CommandError("Los datos de demostración ya existen.")
        azar = random.Random(360)
        hoy = timezone.localdate()

        usuarios = {c: Usuario.objects.create_user(correo=c, password=CLAVE, nombres=n, apellidos=a) for c, n, a, _ in USUARIOS}
        empresa = crear_empresa(usuario=usuarios["propietario@demo.test"], nombre="Hacienda Demo")
        norte = Finca.objects.create(empresa=empresa, nombre="La Esperanza")
        sur = Finca.objects.create(empresa=empresa, nombre="El Rincón")
        for correo, _, _, rol in USUARIOS:
            if rol is None:
                continue
            m = Membresia.objects.create(usuario=usuarios[correo], empresa=empresa, rol=rol)
            if rol in (Rol.MAYORDOMO, Rol.VETERINARIO, Rol.TRABAJADOR):
                AccesoFinca.objects.create(membresia=m, finca=norte)

        nombres = ["Lucero", "Estrella", "Canela", "Mariposa", "Paloma", "Luna", "Sabana", "Morena", "Aurora", "Gitana"]
        vacas = []
        for i in range(24):
            finca = norte if i < 14 else sur
            vaca = Animal.objects.create(
                empresa=empresa, finca=finca, numero_arete=f"CO-{1000 + i}", nombre=nombres[i % 10] if i < 10 else "",
                sexo="hembra", fecha_nacimiento=hoy - timedelta(days=azar.randint(900, 2800)),
            )
            vacas.append(vaca)
        for i in range(6):
            Animal.objects.create(empresa=empresa, finca=norte if i < 3 else sur, numero_arete=f"CO-{2000 + i}", sexo="macho",
                                  fecha_nacimiento=hoy - timedelta(days=azar.randint(300, 900)))

        for vaca in vacas[:16]:
            for d in range(30):
                ProduccionLeche.objects.create(
                    empresa=empresa, animal=vaca, fecha=hoy - timedelta(days=d), jornada="manana",
                    litros=Decimal(azar.randint(60, 120)) / 10,
                )
            base = Decimal(azar.randint(380, 460))
            for meses in (6, 3, 0):
                Pesaje.objects.create(empresa=empresa, animal=vaca, fecha=hoy - timedelta(days=30 * meses), peso_kg=base + (6 - meses) * 4)
        for vaca in vacas[:6]:
            EventoSanitario.objects.create(
                empresa=empresa, animal=vaca, tipo="vacunacion", fecha=hoy - timedelta(days=170), producto="Aftosa",
                proxima_fecha=hoy + timedelta(days=azar.randint(-5, 10)),
            )
        EventoSanitario.objects.create(empresa=empresa, animal=vacas[7], tipo="tratamiento", fecha=hoy - timedelta(days=2),
                                       producto="Antibiótico", periodo_retiro_dias=7)

        Producto.objects.create(empresa=empresa, finca=norte, nombre="Sal mineralizada", stock_minimo=Decimal("50"), cantidad_actual=Decimal("20"))
        Producto.objects.create(empresa=empresa, finca=norte, nombre="Concentrado", stock_minimo=Decimal("200"), cantidad_actual=Decimal("650"))

        for mes in range(6):
            fecha = (hoy.replace(day=1) - timedelta(days=30 * mes)).replace(day=10)
            Transaccion.objects.create(empresa=empresa, tipo="ingreso", categoria="venta_leche", fecha=fecha,
                                       monto=Decimal(azar.randint(9, 14)) * 1_000_000, descripcion="Venta de leche a la cooperativa")
            Transaccion.objects.create(empresa=empresa, tipo="gasto", categoria="alimentacion", fecha=fecha,
                                       monto=Decimal(azar.randint(3, 6)) * 1_000_000, descripcion="Concentrado y sal")
            Transaccion.objects.create(empresa=empresa, tipo="gasto", categoria="mano_de_obra", fecha=fecha,
                                       monto=Decimal("3200000"), descripcion="Nómina")

        for titulo, dias, finca in [("Reparar la cerca del potrero 3", -2, norte), ("Pesar el lote de levante", 3, norte),
                                    ("Revisar el bebedero", 6, sur)]:
            Tarea.objects.create(empresa=empresa, titulo=titulo, finca=finca, fecha_limite=hoy + timedelta(days=dias))

        from apps.alertas.servicios import generar_alertas
        generar_alertas(empresa)
        self.stdout.write(self.style.SUCCESS("Listo: «Hacienda Demo» creada."))
        self.stdout.write(f"Contraseña de todos los usuarios: {CLAVE}")
        for correo, *_ in USUARIOS:
            self.stdout.write(f"  {correo}")
