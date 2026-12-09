# Ganadero 360

Aplicación web ganadera desarrollada con Django.

## Ejecutar en el computador

### Requisitos

- Python 3.12 o superior
- Windows, macOS o Linux

### 1. Crear el entorno virtual

En la carpeta del proyecto:

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Si PowerShell bloquea la activación:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

**macOS/Linux:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Instalar e iniciar

```bash
pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
python manage.py cargar_demo --si-no-existe
python manage.py runserver
```

Abrir en el navegador:

- Aplicación: <http://127.0.0.1:8000/>
- Panel de administración: <http://127.0.0.1:8000/admin/>

### Usuario de demostración

| Usuario | Contraseña |
|---|---|
| `propietario@demo.test` | `Demo-Ganadero-360!` |
| `administrador@demo.test` | `Demo-Ganadero-360!` |
| `mayordomo@demo.test` | `Demo-Ganadero-360!` |
| `veterinario@demo.test` | `Demo-Ganadero-360!` |
| `trabajador@demo.test` | `Demo-Ganadero-360!` |
| `financiero@demo.test` | `Demo-Ganadero-360!` |

## Comandos útiles

```bash
python manage.py check
python manage.py test
python manage.py runserver
```

Detener el servidor: `Ctrl+C`.

## Desplegar una demo pública

Netlify no puede ejecutar directamente Django, porque Django requiere un servidor Python para las sesiones, la base de datos y las vistas. Para mostrar este proyecto use **Render**.

1. Subir el proyecto a GitHub.
2. Crear una cuenta en <https://render.com>.
3. Elegir **New → Blueprint** y seleccionar el repositorio.
4. Render usará `render.yaml` y `build.sh` para instalar, migrar y cargar los datos demo.
5. Abrir la URL final y entrar con `propietario@demo.test` y `Demo-Ganadero-360!`.

Es una demo gratuita temporal: los datos pueden borrarse al reiniciar el servicio.

## Base de datos

El proyecto usa SQLite de forma local. No es necesario configurar PostgreSQL para probarlo o mostrarlo.

Para una producción más estable se debe usar PostgreSQL y guardar el valor `DJANGO_SECRET_KEY` como variable secreta del proveedor.
