# Validación de la fase 2

**Diseño actualizado.** Se revisó Venta en navegador a 390, 1024, 1366, 1600 y 1920 px de ancho. A 1024 × 768 el teclado de cobro se mantuvo a la derecha y a 390 × 844 se apiló debajo. Se comprobó la selección obligatoria de modalidad y operación, el guardado de un borrador por el mesero, el efectivo inicialmente vacío, el rechazo de un importe insuficiente, el vuelto de $3.500 sobre un pago de $10.000 y los folios de la venta de $6.500. También se verificaron el selector de punto, el teclado de caja y el acceso a las pantallas de los perfiles. Las 18 pruebas de Django pasaron en PostgreSQL local. La [galería](../mockups_aprobados/index.html) contiene 21 capturas con datos ficticios.

**Correcciones tras la revisión de requisitos.** Las 18 pruebas de Django pasaron en una base temporal de PostgreSQL local, incluidas las dos pruebas concurrentes. Los casos añadidos cubren pedidos pendientes antiguos, actualizaciones de pantalla sin extender la sesión, preparaciones separadas, reactivación de mesas y detalle de fiados para más de 25 trabajadores. La migración 0002 se aplicó a la base local conservando las cuatro líneas históricas existentes. En el navegador, con datos ficticios, se confirmó un fiado con dos preparaciones, se observó la recepción automática de la comanda en Cocina y se verificaron la entrega, la duración de la ocupación, el desglose del fiado y la reactivación de H7.

**Resultado local** El 1 de diciembre de 2026 a las 22:04 de Chile se ejecutó el script en la Terminal de macOS. Docker Compose inició PostgreSQL 17.11, Django aplicó las migraciones y finalizaron **13 pruebas aprobadas, sin fallos ni omisiones**. La suite duró 1,394 s. [Registro de PostgreSQL](validacion/postgresql-local.txt).

La revisión previa usó Django 5.2.19 y Python 3.14 con SQLite temporal. La comprobación del esquema se ejecutó en PGlite con PostgreSQL 17.5 y el recorrido visual en el navegador por HTTP local. La suite Django configuró un hasher de prueba. El recorrido manual usó PBKDF2 y cuentas ficticias.

| Prueba | Qué se comprobó | Resultado |
|---|---|---|
| Autenticación y permisos | Formulario Django, CSRF en login y API, expiración, revocación, rechazo sin MFA, bloqueo, roles y puntos | Aprobado en la batería Django |
| Confirmación y arqueo | Total de $11.500, vuelto de $8.500, repetición de la misma clave y cierre con diferencia fundamentada | Aprobado. El reintento conservó folios y hubo un cobro |
| Revisión, borradores y autorización | Precio desactualizado, invalidación por cantidad y reversión ante un error al emitir tickets | Aprobado |
| Cocina, mesa y entrega | Proyección sin precios a chef, traslado, liberación tras entrega, saldo, copia y folio estable | Aprobado |
| Consumo, anulación y reporte | Consumo separado de caja, un solo reverso, métricas y administración con campos autorizados | Aprobado |
| Interfaz en navegador | Sesión de cajero, apertura de jornada y caja, venta de $6.500, vuelto $3.500, consulta de comprobante y preparación por chef | Aprobado con SQLite temporal. Se observaron los tres folios y la comanda lista |
| Pantallas | Catálogo de Venta a 1366 × 768, 1024 × 768, 1600 × 1000 y 390 × 844 con imágenes y sin desborde horizontal | Aprobado en el navegador usado. El catálogo y el pedido se apilan a 390 px |
| Esquema y Compose | Iniciar PostgreSQL y aplicar migraciones de autenticación, negocio y sesiones | Contenedor saludable y migraciones aplicadas en la base temporal y en la base de pruebas |
| DDL de PostgreSQL | Ejecutar la instantánea estructural e intentar diez operaciones incompatibles con el modelo. Consultar un ticket JSONB | 26 tablas creadas en PGlite. Diez rechazos previstos y una lectura JSONB verificada |
| Concurrencia en PostgreSQL | Confirmar la misma venta y entregar la última unidad desde dos conexiones independientes | Ambas pruebas pasaron. Se creó un único cobro y se aceptó una única entrega de la última unidad |
| MFA | Inicio con TOTP válido, acceso a Administración y segundo intento con el mismo código | Prueba aprobada. Se concedió el acceso una vez y se rechazó la reutilización |

## Resultados reproducibles

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test web --verbosity 2
```

El último comando usa PostgreSQL con la configuración habitual y crea una base de pruebas. La alternativa `SAFARI_SQLITE=1 python manage.py test web` reproduce los casos compatibles sin Docker en una base temporal. La primera ejecución con SQLite obtuvo diez aprobadas y tres omitidas por las dependencias. La ejecución posterior con PostgreSQL y las dependencias completas aprobó las trece. La validación manual incluyó una venta confirmada y una comanda preparada desde cuentas distintas.

Para repetir la validación nativa, abre Docker Desktop y ejecuta desde la Terminal de macOS en `safari-pos`:

```bash
bash validacion/validar_postgresql.sh
```

Este comando instala las dependencias de Python, crea un contenedor y un volumen de prueba aislados y ejecuta las migraciones y las 13 pruebas. Guarda la salida en `validacion/postgresql-local.txt`. Si el puerto de prueba 55433 está ocupado, elige otro con `SAFARI_TEST_PORT`. El registro de la comprobación del DDL embebido está en `validacion/esquema-postgresql.txt`. PGlite permitió verificar el esquema y sus restricciones. Los bloqueos entre sesiones se comprobaron en PostgreSQL de Docker.

El informe incluye capturas de acceso, venta, confirmación y cocina obtenidas en el navegador con datos ficticios. Para generar las capturas por resolución, inicia Django con el catálogo ficticio local y ejecuta:

```bash
python -m pip install playwright
python -m playwright install chromium
python validacion/revisar_ui.py
```

El script toma capturas de Venta en cinco resoluciones. Agrega `--flujo` en una base local descartable para abrir caja, confirmar una venta ficticia y capturar revisión, caja y entrega. Este script se comprobó por sintaxis. La validación observada en navegador fue manual.

## Criterios de aceptación pendientes del Informe 2

| Caso | Entorno y procedimiento | Evidencia esperada |
|---|---|---|
| P12 · Carga | Preview aislada, 300 productos y 10.000 ventas previas. Ejecutar 20 sesiones con una carga total de 60 ventas por minuto durante 30 minutos | 1.800 ventas sin pérdida ni duplicados. P95 de confirmación ≤ 2 s y de catálogo ≤ 1 s |
| P13 · Continuidad | Interrumpir la conexión en Preview, reintentar con la misma clave y ensayar recuperación con Neon y Vercel | Folios y cobros conciliados antes y después. Registro de recuperación y tiempos |
| P14 · Interfaz | Repetir Venta, catálogos, mesas y entregas en Chrome y Edge y en las cuatro resoluciones | Capturas y registro de navegación, foco y ausencia de desborde |
| P15 · Aceptación | Cinco usuarios realizan diez tareas cada uno sobre datos de prueba | Al menos 45 de 50 tareas sin ayuda y cero errores monetarios |

## Revisiones pendientes

- Compatibilidad Chrome/Edge de todas las pantallas, carga, restauración de respaldo y aceptación con usuarios.
- Compilación XeLaTeX en Overleaf y puesta en marcha Preview–producción.
- Definición académica sobre un segundo motor y validación operativa de anulaciones después del cierre de caja.
