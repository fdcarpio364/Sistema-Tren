# Tren de la Libertad

Aplicación web en Django para reservar, pagar, emitir y validar boletos de la ruta Ibarra–Salinas.
Incluye el flujo completo del boleto, las incidencias del viaje, los indicadores y los reportes.

## Instalar en Windows 11

Necesitas Python 3.10 o superior y PostgreSQL 14 o superior. Abre una terminal en esta carpeta.

```
py -m venv venv
venv\Scripts\python -m pip install -r requirements.txt
venv\Scripts\python crear_env.py
```

1. En pgAdmin, crea una base de datos llamada `tren_libertad`.
2. Abre el archivo `.env` y escribe tu contraseña de PostgreSQL en `DB_PASSWORD`.
3. Ejecuta:

```
venv\Scripts\python manage.py migrate
venv\Scripts\python manage.py datos_iniciales --demo
venv\Scripts\python manage.py runserver
```

`datos_iniciales --demo` muestra en pantalla la contraseña de las cuentas de prueba. Para elegirla tú,
agrega `--clave "TuClave-123"`. Luego abre <http://localhost:8000>.

En Ubuntu es igual, con `python3` y `venv/bin/python`.

**Vistazo rápido sin PostgreSQL:** pon `DB_ENGINE=sqlite` en `.env`. SQLite no bloquea filas, así que no sirve
para demostrar el control de compras simultáneas.

## Actualizar desde la fase 1

Copia tu archivo `.env` a esta carpeta, instala de nuevo los requisitos y ejecuta:

```
venv\Scripts\python manage.py migrate
venv\Scripts\python manage.py datos_iniciales --demo --restablecer-permisos
```

La base de datos se conserva. La segunda orden crea los dos roles nuevos y muestra la contraseña de sus cuentas.

## Cuentas de prueba

| Correo | Rol | Pantalla inicial |
|---|---|---|
| admin@tren.test | Administrador del sistema | Viajes y tarifas |
| boleteria@tren.test | Operador de boletería | Boletería |
| control@tren.test | Personal de control | Abordaje |
| operador@tren.test | Operador ferroviario | Operación |
| seguridad@tren.test | Administrador de seguridad | Auditoría |
| soporte@tren.test | Soporte técnico | Incidencias |
| gestor@tren.test | Gestor institucional | Indicadores |
| turista@tren.test | Turista | Mis reservas |

## Recorrido para la demostración

1. Sin ingresar, elige la salida de hoy, llena los pasajeros y reserva. Cédula válida de prueba: `1710034065`.
2. Paga y elige «Aprobar pago». Aparecen los boletos con QR; el correo queda en la carpeta `correos/`.
3. Ingresa como `control@tren.test`, escribe el código manual del boleto y confirma el abordaje.
4. Valida el mismo boleto otra vez: el sistema lo rechaza.
5. Ingresa como `seguridad@tren.test` y revisa el rastro de cada paso.

El viaje de hoy se crea al cargar los datos. Otro día, vuelve a ejecutar `datos_iniciales --demo`.

## Pruebas

```
venv\Scripts\python manage.py test --settings=config.settings.pruebas
```

Incluyen la de RNF-04: 20 solicitudes simultáneas para 5 cupos, repetida 10 veces.

## Tarea programada

Los cupos quedan libres en el instante en que vence la reserva. Esta tarea actualiza el estado y la auditoría:

```
venv\Scripts\python manage.py liberar_cupos --cada 60
```

## Organización del código

Cada app separa **modelos** (`models.py`), **reglas de negocio** (`services.py`) y **vistas** (`views.py`).
Django llama *view* a lo que MVC llama controlador, y *template* a lo que MVC llama vista.

| App | Contenido | Requisitos |
|---|---|---|
| `usuarios` | Cuentas, acceso, roles y permisos | RF-001, RF-002 |
| `viajes` | Estaciones, rutas, tarifas, viajes y operación | RF-003, RF-008_01 a 03 |
| `reservas` | Reserva temporal, pasajeros y boletería | RF-004 |
| `pagos` | Pagos y adaptador de la pasarela | RF-005 |
| `boletos` | Emisión, QR, PDF y correo | RF-006 |
| `abordaje` | Validación y registro de abordaje | RF-007_01, RF-007_03 |
| `incidencias` | Novedades, retrasos, cancelación y estado del viaje | RF-008_04 |
| `reportes` | Indicadores y reportes en PDF, Excel y XML | RF-009 |
| `auditoria` | Bitácora que solo admite altas | RF-010 |
| `configuracion` | Políticas y cifrado de datos | RU-29 |

Decisiones que conviene conocer:

- **Sobreventa:** `reservas/services.py` bloquea la fila del viaje (`select_for_update`) antes de contar cupos.
- **Pago repetido:** cada aviso se aplica una sola vez, aunque la pasarela lo envíe varias.
- **Pago tardío:** se acepta si quedan cupos; si no, queda «por devolver».
- **Boletos:** no se crean, editan ni borran a mano. Solo nacen de un pago aprobado.
- **Datos personales:** documento y teléfono se guardan cifrados con `CLAVE_CIFRADO`. Respalda esa clave: sin ella no se recuperan.

Supuestos por confirmar: reserva de 15 minutos, máximo 8 pasajeros, tarifa de niños hasta 11 años y de adultos
mayores desde 65, y valor de $10 para ambas. Los $20 y $40 vienen del caso.

## Modelos y controladores

Correspondencia entre la plantilla en Laravel, el diagrama de clases y este proyecto.

| Plantilla Laravel | Clase del diagrama | Modelo | Controlador (`views.py`) |
|---|---|---|---|
| `User` | Usuario, Rol | `usuarios/models.py` (roles: grupos de Django) | `usuarios/views.py` |
| `tren`, `TrenController` | Ruta, Viaje | `viajes/models.py` | `viajes/views.py` |
| `tarifa`, `TarifaController` | Tarifa | `viajes/models.py` | `viajes/views.py` (`editar`) |
| `recerva`, `RecervaController` | Reserva, Pasajero | `reservas/models.py` | `reservas/views.py` |
| `pagos`, `PagosController` | Pago, IPasarelaPago | `pagos/models.py`, `pagos/pasarela.py` | `pagos/views.py` |
| `Boleto`, `BoletoController` | Boleto | `boletos/models.py` | `boletos/views.py` |
| `boleteria`, `BoleteriaController` | Boletería | Sin tabla: usa Reserva y Pago | `reservas/views.py` (`boleteria`, `cobrar`) |
| — | Abordaje | `abordaje/models.py` | `abordaje/views.py` |
| — | Incidencia | `incidencias/models.py` | `incidencias/views.py` |
| — | Indicador, Reporte | `reportes/indicadores.py`, `reportes/models.py` | `reportes/views.py` |
| — | IAuditable | `auditoria/models.py` | `auditoria/views.py` |

## Desplegar

`despliegue/nginx.conf` tiene la configuración de NGINX. En producción usa las variables
`DJANGO_SETTINGS_MODULE=config.settings.produccion` y `DETRAS_DE_PROXY=true`, y luego:

```
python manage.py collectstatic
waitress-serve --listen=127.0.0.1:8080 --trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-proto config.wsgi:application   (Windows)
gunicorn --bind 127.0.0.1:8080 --workers 3 config.wsgi:application  (Ubuntu)
```

Las opciones `--trusted-proxy` son necesarias: sin ellas Waitress descarta el aviso de HTTPS que envía NGINX y la
página se redirige sin fin.

La pasarela incluida es una simulación y se desactiva en producción. Para cobrar de verdad hay que escribir un
adaptador del proveedor en `apps/pagos/pasarela.py` e indicarlo en `PASARELA_PAGOS`.

Para usar la cámara desde un teléfono, el sitio debe abrirse con HTTPS.
