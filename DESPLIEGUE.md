# Preparar Vercel y Neon

1. Conserva `safari-pos/` como carpeta raíz de Vercel si publicas el proyecto entero en un repositorio privado de GitHub. Vercel detecta `manage.py`, obtiene la entrada WSGI de Django y recoge los estáticos a partir de `STATIC_ROOT`. [Documentación oficial de Django en Vercel](https://vercel.com/docs/frameworks/full-stack/django).
2. Crea una base o rama de Neon para Preview y otra separada para producción. Añade a cada entorno un `DATABASE_URL` de su rama con conexión agrupada y TLS. Usa una conexión directa para migraciones manuales con un rol autorizado a editar el esquema. [Documentación oficial de conexiones de Neon](https://neon.com/docs/connect/connection-pooling).
3. Configura `DJANGO_SECRET_KEY` y `SAFARI_MFA_KEY` por entorno. Habilita el acceso a las variables del sistema en Vercel. Django acepta los dominios que Vercel informa en `VERCEL_URL`, `VERCEL_PROJECT_PRODUCTION_URL` y `VERCEL_BRANCH_URL`. Añade los dominios adicionales en `DJANGO_ALLOWED_HOSTS`, separados por comas y sin `https://`. Si necesitas aceptar orígenes distintos para CSRF, configúralos con su esquema en `DJANGO_CSRF_TRUSTED_ORIGINS`. Las cookies de sesión y CSRF requieren HTTPS. En producción, MFA es obligatorio por defecto. Para permitir que una cuenta operativa ingrese solo con contraseña, configura `SAFARI_MFA_EXEMPT_ACCOUNT` con su nombre de usuario. Las cuentas administrativas siempre requieren MFA.
4. En una terminal con las credenciales de la rama correcta cargadas como variables de entorno, ejecuta los comandos a continuación. Usa la conexión directa para estos comandos y el URL agrupado para Vercel.

```bash
export SAFARI_PRODUCTION=1
python manage.py check --deploy
python manage.py migrate --plan
python manage.py migrate
python manage.py crear_operador operador --nombre 'Administrador del POS'
python manage.py configurar_mfa operador
```

5. Publica primero una Preview protegida. Verifica sesión, acceso por punto, CSRF, caja, confirmación, comandas, entrega, reportes y estáticos. Registra evidencias antes de habilitar producción. Mantén perfiles operativos separados y habilita la contraseña y, cuando corresponda, MFA desde la terminal de soporte. Un cambio de clave de cifrado requiere volver a registrar los factores de los usuarios.

Si la página devuelve 400 al abrirla, revisa los logs de ejecución. Si aparece `Invalid HTTP_HOST header`, comprueba el dominio que indica ese mensaje. Agrega el dominio exacto a `DJANGO_ALLOWED_HOSTS` para el entorno correspondiente y vuelve a desplegar.

En las pruebas de concurrencia, usa un PostgreSQL de prueba separado con permisos para que Django cree su base temporal. El informe conserva como pendientes las pruebas sobre Neon/Vercel y el protocolo operativo de respaldo, restauración y recuperación de cuentas.

## Terminal de tarjetas en Vercel

La terminal de tarjetas usa datos ficticios de un proyecto Neon separado. Puedes probarla en una Preview con la rama `safari-tarjetas` y luego publicarla en el dominio principal. En Neon, copia ambas conexiones desde **Connect**. Usa la directa para preparar la base y la agrupada para Vercel.

Desde `safari-pos`, genera dos claves nuevas y consérvalas para los pasos siguientes.

```zsh
source .venv/bin/activate
python -c 'import secrets; print(secrets.token_urlsafe(50))'
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

En esa misma terminal, carga la conexión directa y pega las claves cuando el comando las pida. El sembrado pedirá contraseñas de al menos 15 caracteres para las cinco cuentas. David usa el usuario `lucia`. Registra su secreto TOTP en el autenticador si vas a probar Administración.

```zsh
(
  set -e
  export SAFARI_PRODUCTION=1 SAFARI_TERMINAL_DEMO=1
  read -rs 'SAFARI_DEMO_DATABASE_URL?Conexión directa de Neon de la demo: '; echo
  read -rs 'DJANGO_SECRET_KEY?Clave de Django de la demo: '; echo
  read -rs 'SAFARI_MFA_KEY?Clave Fernet de la demo: '; echo
  export SAFARI_DEMO_DATABASE_URL DJANGO_SECRET_KEY SAFARI_MFA_KEY
  python manage.py migrate
  python manage.py sembrar_safari
  python manage.py configurar_mfa lucia
)
```

Guarda y publica el cambio en la rama de Preview.

```bash
git status --short
git add -A
git commit -m "Agregar terminal de tarjetas de Safari"
git push origin HEAD:safari-tarjetas
```

En Vercel abre **Settings → Environment Variables**. Elige **Preview** y limita estas cuatro variables a la rama `safari-tarjetas`.

| Variable | Valor |
| --- | --- |
| `SAFARI_TERMINAL_DEMO` | `1` |
| `SAFARI_DEMO_DATABASE_URL` | Conexión agrupada del proyecto Neon de la demo |
| `DJANGO_SECRET_KEY` | Clave de Django generada para la demo |
| `SAFARI_MFA_KEY` | Clave Fernet usada para registrar el autenticador de David |

Habilita las variables del sistema en Vercel y **Vercel Authentication** para Preview en **Settings → Deployment Protection**. Abre **Deployments**, elige el despliegue de `safari-tarjetas` y pulsa **Redeploy** para aplicar las variables. Abre `/terminal/` en la URL de esa Preview.

### Abrir la baraja en el dominio principal

En **Settings → Environment Variables**, añade estas entradas con alcance **Production** antes de publicar en `main`.

| Variable | Valor |
| --- | --- |
| `SAFARI_TERMINAL_DEMO` | `1` |
| `SAFARI_DEMO_DATABASE_URL` | La misma conexión agrupada de Neon de la Preview |
| `SAFARI_DEMO_MFA_KEY` | El mismo valor que `SAFARI_MFA_KEY` de la Preview de `safari-tarjetas` |

La configuración de la demo toma su base de `SAFARI_DEMO_DATABASE_URL` y su cifrado MFA de `SAFARI_DEMO_MFA_KEY`. Conserva las entradas de Production para `DATABASE_URL`, `DJANGO_SECRET_KEY` y `SAFARI_MFA_KEY`. Si usas la misma base para la Preview y el dominio principal, ambos compartirán los datos ficticios, incluidas las cajas y ventas.

En **Settings → Deployment Protection**, **Standard Protection** permite que el dominio de producción abra sin iniciar sesión en Vercel. La terminal sigue pidiendo credenciales al iniciar la operación y David sigue usando el autenticador.

Publica los cambios desde la rama `main`. Al completarse el despliegue de Production, abre el dominio del Overview en una ventana privada para ver la baraja.

## Comprobante QR y avisos de cocina

La migración `0003_avisos_pedido` agrega las suscripciones de notificación a la misma base que usa el POS. Para el dominio principal con tarjetas, aplica la migración al proyecto **Neon de la demo**, usando su conexión directa. Conserva el mismo destino que ya usas en `SAFARI_DEMO_DATABASE_URL` de Production.

```zsh
.venv/bin/python -m pip install -r requirements.txt
(
  set -e
  export VERCEL=0 SAFARI_PRODUCTION=1 SAFARI_TERMINAL_DEMO=1
  read -rs 'SAFARI_DEMO_DATABASE_URL?URL directa de Neon de la demo: '; echo
  read -rs 'DJANGO_SECRET_KEY?DJANGO_SECRET_KEY de Production: '; echo
  export SAFARI_DEMO_DATABASE_URL DJANGO_SECRET_KEY
  .venv/bin/python manage.py migrate
)
.venv/bin/python manage.py generar_clave_push
```

El último comando imprime la clave privada Web Push. En **Vercel → Settings → Environment Variables**, agrega estas entradas para **Production**.

| Variable | Valor |
| --- | --- |
| `SAFARI_PUSH_PRIVATE_KEY` | La clave que imprimió `generar_clave_push` |
| `SAFARI_PUSH_CONTACT` | Un correo de contacto con el prefijo `mailto:`, por ejemplo `mailto:soporte@example.org` |

El QR y el seguimiento funcionan con cualquiera de las modalidades de venta. El botón de aviso aparece mientras cocina está preparando el pedido. Con la página visible ofrece un aviso sonoro y vibración según la compatibilidad del teléfono. Para recibir Web Push en segundo plano se necesitan las dos variables anteriores, un navegador compatible y el permiso del visitante. Para probar, abre el POS en el dominio principal, vende una hamburguesa con **Retiro en barra**, escanea el QR en **Chrome para Android** y pulsa **Avísame cuando esté listo**. Después, marca esa comanda como lista desde Cocina en el mismo dominio. Cada enlace de seguimiento dura 24 horas.

## Actualización del menú para la fila

El menú comparte la base de la terminal. La migración `0004_pedidos_fila` crea una tabla temporal de pedidos. Conserva las claves de Django, MFA y Web Push que ya usa Production.

1. En Neon, abre el proyecto de la demo de las tarjetas, pulsa **Connect** y selecciona la misma rama y base que usa `SAFARI_DEMO_DATABASE_URL`. Desactiva **Connection pooling** y copia solo la URL directa que empieza por `postgresql://`. Evita pegarla en el chat o en archivos de Git.
2. En la carpeta `safari-pos`, ejecuta este bloque en Terminal de macOS. La entrada de la URL está oculta. La clave temporal de Django solo permite iniciar el proceso local de migración y se descarta al salir del bloque. Las claves de Vercel permanecen intactas.

```zsh
(
  set -e
  export VERCEL=0 SAFARI_PRODUCTION=1 SAFARI_TERMINAL_DEMO=1
  read -rs 'SAFARI_DEMO_DATABASE_URL?URL directa de Neon de la demo: '
  echo
  export SAFARI_DEMO_DATABASE_URL
  export DJANGO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(50))')"
  .venv/bin/python manage.py migrate --noinput
  .venv/bin/python manage.py showmigrations negocio
)
```

3. Comprueba que figura `[X] 0004_pedidos_fila`. Publica los cambios en la rama de producción y espera a que Vercel muestre **Ready**.
4. Abre el dominio principal, entra como cajero y selecciona **Restaurante**. En **Venta** o **Caja**, amplía el QR del menú e imprime el cartel desde ese dominio. El enlace apunta a `/menu/<punto>/` y conserva el catálogo actualizado mientras el punto siga activo. En localhost utiliza **Abrir menú** en el mismo computador.
5. Arma un pedido en el teléfono, toca **Ver pedido → Generar código para caja** y dicta los seis dígitos. En **Venta → Cargar pedido de la fila**, usa el teclado táctil. Revisa los productos, elige la modalidad y cobra. El código vence en 90 minutos y se consume al confirmar la venta. El QR del comprobante se usa para seguir la preparación.
6. Prueba **Avísame cuando esté listo** en el seguimiento de una venta con cocina. Espera la confirmación del registro y marca la comanda como lista con el perfil de chef. Si el navegador muestra que el aviso solo está disponible en esta página, mantenla visible. Para revisar errores de envío en Vercel busca «Web Push» en los registros del servidor. El retiro de barra se registra aparte.

## Jornadas consecutivas para la demostración

La migración `0005_jornadas_repetibles_demo` permite crear jornadas sucesivas
en una misma fecha exclusivamente con `SAFARI_TERMINAL_DEMO=1`. Cada jornada
conserva sus propias cajas, ventas y cierres. La restricción de una sola
jornada abierta simultáneamente se mantiene. En modo normal, la fecha sigue
siendo única para una jornada no repetible.

Aplica la migración con la conexión directa a la base Neon de demostración,
siguiendo el bloque del menú para la fila y conservando los secretos vigentes.
Verifica que `showmigrations negocio` marque
`[X] 0005_jornadas_repetibles_demo` antes de publicar la aplicación actualizada.
No reinicies la base ni ejecutes nuevamente la carga de catálogos.
La migración conserva los registros existentes.

Para probar, cierra todas las cajas y la jornada común. El botón **Abrir nueva
jornada común** permite otro ensayo en la misma fecha. Ingresa un fondo nuevo.
Los reportes por período incluyen las ventas de todas las jornadas de ese
período. Si se utiliza la versión normal, aplica también esta migración sobre
su base autorizada antes de actualizar dicha aplicación.
