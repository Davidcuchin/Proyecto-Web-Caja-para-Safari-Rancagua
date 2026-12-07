# Preparar Vercel y Neon

1. Conserva `safari-pos/` como carpeta raíz de Vercel si publicas el proyecto entero en un repositorio privado de GitHub. Vercel detecta `manage.py`, obtiene la entrada WSGI de Django y recoge los estáticos a partir de `STATIC_ROOT`. [Documentación oficial de Django en Vercel](https://vercel.com/docs/frameworks/full-stack/django).
2. Crea una base o rama de Neon para Preview y otra separada para producción. Añade a cada entorno un `DATABASE_URL` de su rama con conexión agrupada y TLS. Usa una conexión directa para migraciones manuales con un rol autorizado a editar el esquema. [Documentación oficial de conexiones de Neon](https://neon.com/docs/connect/connection-pooling).
3. Configura `DJANGO_SECRET_KEY`, `SAFARI_MFA_KEY`, `DJANGO_ALLOWED_HOSTS` y, cuando corresponda, `DJANGO_CSRF_TRUSTED_ORIGINS`. Pon hosts sin esquema en la primera lista de dominios y orígenes HTTPS completos en la segunda. Separa claves por entorno. Vercel activa la configuración de producción a través de `VERCEL=1`. Las cookies de sesión/CSRF requieren HTTPS y todas las cuentas requieren MFA en ese entorno.
4. En una terminal con las credenciales de la rama correcta cargadas como variables de entorno, ejecuta los comandos a continuación. Usa la conexión directa para estos comandos y el URL agrupado para Vercel.

```bash
export SAFARI_PRODUCTION=1
python manage.py check --deploy
python manage.py migrate --plan
python manage.py migrate
python manage.py crear_operador operador --nombre 'Administrador del POS'
python manage.py configurar_mfa operador
```

5. Publica primero una Preview protegida. Verifica sesión, acceso por punto, CSRF, caja, confirmación, comandas, entrega, reportes y estáticos. Registra evidencias antes de habilitar producción. Mantén perfiles operativos separados y habilita contraseña y MFA de cada cuenta desde la terminal de soporte. Un cambio de clave de cifrado requiere volver a registrar los factores de los usuarios.

En las pruebas de concurrencia, usa un PostgreSQL de prueba separado con permisos para que Django cree su base temporal. El informe conserva como pendientes las pruebas sobre Neon/Vercel y el protocolo operativo de respaldo, restauración y recuperación de cuentas.
