"""Roles y permisos fijos de la v1.

El superadministrador de la plataforma NO es un rol de empresa: se identifica con
``Usuario.is_superuser``. Los permisos viven en código (no en la base de datos) para que
sean revisables; la estructura permite migrar luego a roles personalizados por empresa.
"""
from django.db import models


class Rol(models.TextChoices):
    PROPIETARIO = "propietario", "Propietario"
    ADMINISTRADOR = "administrador", "Administrador de empresa"
    MAYORDOMO = "mayordomo", "Administrador de finca / Mayordomo"
    VETERINARIO = "veterinario", "Veterinario"
    TRABAJADOR = "trabajador", "Trabajador"
    FINANCIERO = "financiero", "Administrador financiero"


TODOS_LOS_PERMISOS = frozenset({
    "empresa.ver", "empresa.administrar", "empresa.transferir", "suscripcion.administrar",
    "miembros.ver", "miembros.administrar",
    "empleados.ver", "empleados.administrar",
    "fincas.ver", "fincas.administrar",
    "animales.ver", "animales.administrar",
    "salud.ver", "salud.administrar",
    "reproduccion.ver", "reproduccion.administrar",
    "pesajes.ver", "pesajes.administrar",
    "alimentacion.ver", "alimentacion.administrar",
    "produccion.ver", "produccion.administrar", "produccion.registrar",
    "inventario.ver", "inventario.administrar",
    "finanzas.ver", "finanzas.administrar",
    "tareas.ver", "tareas.administrar", "tareas.completar",
    "reportes.ver", "auditoria.ver",
})

PERMISOS_POR_ROL = {
    Rol.PROPIETARIO: TODOS_LOS_PERMISOS,
    Rol.ADMINISTRADOR: TODOS_LOS_PERMISOS - {"empresa.transferir", "suscripcion.administrar"},
    Rol.MAYORDOMO: frozenset({
        "empresa.ver", "fincas.ver", "empleados.ver", "reportes.ver",
        "animales.ver", "animales.administrar",
        "salud.ver",
        "reproduccion.ver", "reproduccion.administrar",
        "pesajes.ver", "pesajes.administrar",
        "alimentacion.ver", "alimentacion.administrar",
        "produccion.ver", "produccion.administrar", "produccion.registrar",
        "inventario.ver", "inventario.administrar",
        "tareas.ver", "tareas.administrar", "tareas.completar",
    }),
    Rol.VETERINARIO: frozenset({
        "empresa.ver", "fincas.ver", "animales.ver", "reportes.ver",
        "salud.ver", "salud.administrar",
        "reproduccion.ver", "reproduccion.administrar",
        "pesajes.ver", "pesajes.administrar",
        "alimentacion.ver",
        "tareas.ver",
    }),
    Rol.TRABAJADOR: frozenset({
        "empresa.ver", "fincas.ver", "animales.ver",
        "pesajes.ver", "pesajes.administrar",
        "alimentacion.ver", "alimentacion.administrar",
        "produccion.ver", "produccion.registrar", "inventario.ver",
        "tareas.ver", "tareas.completar",
    }),
    Rol.FINANCIERO: frozenset({
        "empresa.ver", "fincas.ver", "empleados.ver",
        "finanzas.ver", "finanzas.administrar",
        "inventario.ver", "reportes.ver",
    }),
}

# Roles que ven todas las fincas de la empresa. El resto solo ve las fincas asignadas.
ROLES_CON_TODAS_LAS_FINCAS = frozenset({Rol.PROPIETARIO, Rol.ADMINISTRADOR, Rol.FINANCIERO})

# Descripción corta que se muestra al elegir un rol.
DESCRIPCION_DE_ROL = {
    Rol.PROPIETARIO: "Controla toda la empresa, incluida la propiedad y el plan.",
    Rol.ADMINISTRADOR: "Administra la operación y las personas. No transfiere la propiedad.",
    Rol.MAYORDOMO: "Maneja los animales, la producción y las tareas de sus fincas.",
    Rol.VETERINARIO: "Registra salud y reproducción de las fincas asignadas.",
    Rol.TRABAJADOR: "Consulta animales y registra lo que pasa en el campo.",
    Rol.FINANCIERO: "Lleva ingresos y gastos de todas las fincas. No ve la salud de los animales.",
}
