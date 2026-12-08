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
