#!/usr/bin/env bash
# Se ejecuta en cada despliegue en Render. Prepara la base de datos y carga la demo.
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py makemigrations cuentas empresas fincas ganaderia sanidad reproduccion pesajes produccion alimentacion inventario finanzas empleados tareas alertas panel juego auditoria
python manage.py migrate --noinput
python manage.py cargar_demo --si-no-existe
