# Arquitectura — Ganadero 360

## Multiempresa

Una sola base de datos y un solo esquema. Todo modelo operativo hereda de `ModeloDeEmpresa` (`empresa` obligatorio y no editable).

Defensas, de afuera hacia adentro:

1. **URL:** todo lo operativo cuelga de `/o/<slug_empresa>/…`. `MiddlewareDeEmpresa` exige sesión y una `Membresia` activa en esa empresa; si no, **404** (no revela si la empresa existe). Ser superusuario de plataforma no sustituye la membresía.
2. **Permiso:** `MixinPermisoEmpresa` valida el permiso del rol (403).
3. **Consulta:** las vistas parten de `Modelo.objects.para_membresia(request.membresia)`, que filtra por empresa y, para roles restringidos, por fincas asignadas. Un `pk` de otra empresa o finca produce 404. Las vistas de edición y retiro de miembros e invitaciones buscan siempre dentro de `request.empresa`.
4. **Formulario:** `empresa` no es editable (no se acepta desde el POST); los selectores (responsable, fincas, nuevo propietario) se limitan a la empresa.
5. **Modelo:** `relaciones_de_empresa` verifica en `save()` que las relaciones pertenezcan a la misma empresa. Restricciones únicas por empresa en la base de datos.

Limitación conocida: `bulk_create()` y `QuerySet.update()` no pasan por `save()`; al usarlos hay que respetar la empresa manualmente.

## Modelo de datos

```
Usuario (correo único) ──< Membresia >── Empresa
                             │  rol, estado        slug, activa
                             │  UNIQUE(usuario, empresa)
                             │  UNIQUE(empresa) WHERE rol=propietario AND estado=activa
                             │
                             ├──< AccesoFinca >── Finca ──< Lote
                             │                     │ │        ↑
                             │                     │ └──< Animal >── Raza (especie)
                             │                     │      │ madre, padre → Animal
                             │                     │      └──< MovimientoAnimal (origen, destino)
                             │                     │ empresa, UNIQUE(lower(nombre), empresa)
                             │                     └ responsable → Membresia
Invitacion ──< FincaDeInvitacion >── Finca
  correo, rol, codigo, token, estado, vence_en

RegistroAuditoria (empresa, usuario, acción, módulo, objeto, detalle JSON, IP) — inmutable
```

- `Animal`: `UNIQUE(empresa, numero_arete)`. Estados: activo, vendido, muerto, inactivo.
- `MovimientoAnimal` es el historial: ingreso, traslado, venta, salida y muerte. Se crea solo con `servicios.registrar_movimiento`, que bloquea la fila (`select_for_update`), comprueba el alcance del usuario y valida el destino. La finca de un animal solo cambia por un traslado.
- Coherencia en el modelo (`save()`): el lote es de la finca del animal, la raza es de su especie, la madre es hembra, el padre es macho y nadie es su propio padre.
- Eliminación lógica mediante `estado` (animales, fincas, membresías); no se borran historiales.

## Roles y permisos (v1)

Fijos y definidos en código (`apps/empresas/roles.py`). `ROLES_CON_TODAS_LAS_FINCAS` (propietario, administrador, financiero) ven todas las fincas; el resto, solo las de `AccesoFinca`. Las vistas solo preguntan `membresia.tiene_permiso("…")`, así que migrar a roles personalizados por empresa no obliga a tocarlas.

## Reglas de propiedad y de equipo (en `apps/empresas/servicios.py`)

- Un propietario activo por empresa (restricción de base de datos).
- Ninguna invitación ni cambio de rol puede otorgar la propiedad; solo `transferir_propiedad`, que inicia el propietario y exige su contraseña. El anterior queda como administrador.
- No se puede retirar al propietario ni cambiar su rol por otra vía. Nadie cambia su propio rol.
- Solo el propietario crea, modifica, invita o retira administradores.
- Al retirar a un miembro pierde el acceso al instante, se le quitan las fincas y se libera como responsable.
- Cambiar a un rol que ve todas las fincas limpia las fincas asignadas.

## Invitaciones

Código de 8 caracteres (sin caracteres ambiguos) y token de 32 bytes para el enlace. Exigen que el **correo de la cuenta coincida** con el invitado, vencen (`DIAS_VIGENCIA_INVITACION`), se revocan o rechazan y se usan una sola vez. Los fallos devuelven el mismo mensaje para no revelar si un código existe, y la página del enlace no muestra datos de la empresa a una cuenta que no sea la invitada. El correo sale por consola en desarrollo (SMTP por variables de entorno después).

Aclaración de alcance: la invitación la emite el administrador y **la persona invitada la acepta o rechaza**. Una solicitud de ingreso iniciada por la persona (que el administrador apruebe) no existe todavía.

## Recuperación de contraseña

Vistas estándar de Django con plantillas en español. `FormularioRecuperarClave` busca por `correo` y `esta_activo`, y la respuesta es idéntica exista o no la cuenta.

## Registros de un animal (Fase 4)

`EventoSanitario`, `EventoReproductivo` y `Pesaje` heredan de `ModeloDeRegistroAnimal` (`apps/nucleo/models.py`): animal, fecha, observaciones y quién lo registró. Su consulta (`ConsultaDeRegistros`) filtra por empresa y por `animal__finca`, así que el alcance por finca se hereda del animal.

`apps/nucleo/registros.py` aporta lo común: formulario base (el animal solo puede elegirse dentro del alcance de la persona y activo; al editar no cambia), filtro, vistas de lista/crear/editar y `guardar_registro`, que vuelve a comprobar permiso y alcance y deja auditoría.

- Permisos nuevos: `pesajes.ver` y `pesajes.administrar`.
- El estado reproductivo no se guarda: se deduce de los eventos (`reproduccion/estado.py`, función pura probada sin base de datos).
- Gestación por especie en `reproduccion/models.py` (`DIAS_DE_GESTACION`).
- La próxima aplicación sanitaria (`proxima_fecha`) y el fin del retiro son la base de las alertas de la Fase 7.
- Límite: los registros no se eliminan, solo se editan (queda auditoría de los campos cambiados).

## Inventario, alimentación y producción (Fase 5)

- `Producto` pertenece a una finca (el alcance por finca es directo). `cantidad_actual` no es editable y tiene `CHECK >= 0`; solo cambia con `inventario.servicios.aplicar_movimiento`, que bloquea la fila (`select_for_update`), valida y deja un `MovimientoInventario` inmutable con el saldo resultante.
- `aplicar_movimiento` comprueba el alcance pero no el permiso; `registrar_movimiento` agrega el permiso `inventario.administrar`. Así alimentación descuenta con su propio permiso (`alimentacion.administrar`) sin dar acceso general al inventario.
- `RegistroAlimentacion` guarda su `movimiento` de salida (uno a uno). Registrar y anular son transacciones: si el inventario falla, no queda nada a medias. Anular crea una entrada compensatoria y marca el registro; no se borra.
- `ProduccionLeche` es un registro de animal (hereda el alcance por animal): único por vaca, día y jornada, solo hembras.
- El costo por unidad de las entradas queda guardado para calcular costos de alimentación y producción en la Fase 6 (finanzas).
- Los avisos de existencia baja y de retiro vigente (`sanidad.servicios.retiro_vigente`) alimentan las alertas de la Fase 7.

## Finanzas, empleados y tareas (Fase 6)

- `Transaccion` (ingreso o gasto) tiene finca opcional; el modelo exige que la categoría corresponda al tipo. Solo propietario, administrador y financiero tienen permisos de finanzas, y los tres ven todas las fincas, de modo que el alcance por finca no recorta sus datos.
- `Empleado` no es un usuario: puede no tener cuenta. Mínimo privilegio por campo: nombre, cargo y teléfono con `empleados.ver`; cédula con `empleados.administrar`; salario con `finanzas.ver` (y su edición con `finanzas.administrar`). La cédula es única por empresa cuando existe.
- `Tarea` usa una consulta propia: los roles de alcance restringido ven las tareas de sus fincas **y** las que les asignaron. El estado no se edita en el formulario: cambia con `tareas.servicios.cambiar_estado`, que valida alcance, transición y quién puede hacerla (el responsable inicia y completa; solo `tareas.administrar` cancela o reabre).
- Asignación: `personas_asignables` limita a quien tiene acceso a la finca de la tarea, y a un mayordomo solo le ofrece personas con las que comparte finca.
- `apps/nucleo/exportacion.py` concentra la neutralización de fórmulas en CSV (animales y finanzas).
- Base para la Fase 7: tareas vencidas, existencia baja, vacunas por vencer y resúmenes mensuales alimentan alertas y dashboards.

## Panel, alertas y reportes (Fase 7)

- `alertas.Alerta` guarda un aviso por causa (`clave` única por empresa). `generar_alertas` detecta, crea, actualiza y resuelve; una alerta descartada no vuelve. El permiso necesario para verla queda en la propia alerta y se filtra, junto con la finca, en `ConsultaDeAlertas.para_membresia`. Se ejecuta por comando y cron; cuando exista cola de tareas bastará con invocar `generar_para_todas_las_empresas`.
- `panel.servicios.datos_del_panel` arma solo los bloques cuyo permiso tiene la membresía; todo sale de consultas `para_membresia`.
- `panel.reportes` es un registro de reportes; cada uno declara el permiso de su módulo. La vista exige además `reportes.ver`, valida la finca con un selector limitado al alcance y audita cada exportación.
- Las gráficas usan Chart.js con datos entregados por `json_script`, sin JavaScript en línea.

## Nombres exigidos por Django

`Usuario` expone `is_active` e `is_staff` como propiedades sobre `esta_activo` y `es_staff`, porque la autenticación y el panel de administración de Django leen esos nombres. `is_superuser` viene de `PermissionsMixin`.

## Preparación para fases siguientes

- **Suscripciones (F8):** `Empresa` es el punto de enganche; los límites se comprobarán en los servicios de creación (fincas, animales, usuarios).
- **IA (F8):** una capa de consultas por rol reutilizará `para_membresia`, de modo que el asistente solo vea lo que el usuario puede ver.
- **Alertas (F7):** comandos Django programados con cron.
## Archivos (Fase 3)

- `RutaPrivada` guarda en `privado/empresa_<id>/<carpeta>/<uuid>.<ext>`; el nombre original nunca se usa.
- `MEDIA_URL` no se enruta. Cada imagen tiene su vista (`ganaderia:foto`, `fincas:foto`, `empresas:logo`) que exige sesión, membresía activa, permiso y alcance de fincas, y responde con `Cache-Control: private` y CSP restrictiva.
- Validación: extensiones permitidas (sin SVG), máximo 3 MB y verificación del contenido con Pillow.
- `MixinArchivosReemplazables` agrega la casilla «quitar» y borra el archivo anterior al reemplazarlo.
- Límite: en producción conviene que Nginx sirva los archivos con `X-Accel-Redirect` desde estas mismas vistas; hoy los transmite Django.
