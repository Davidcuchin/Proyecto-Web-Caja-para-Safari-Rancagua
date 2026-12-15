# Parque Safari Rancagua · Punto de venta

Django, PostgreSQL 17 e interfaz web adaptable para venta, caja, mesas, cocina, entregas y administración. Los cuatro perfiles ingresan con su propia cuenta. Los cambios llegan al servidor y se conservan en la base. El carrito abierto vive en la pantalla hasta guardarlo o confirmarlo.

## Ejecutar en tu Mac

Abre Docker Desktop y espera a que el motor esté disponible. Desde la carpeta `safari-pos`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
docker compose up -d --wait
python manage.py migrate
python manage.py sembrar_safari
python manage.py runserver 127.0.0.1:8000
```

Abre [http://127.0.0.1:8000/](http://127.0.0.1:8000/). El sembrado agrega puntos, mesas, catálogo y trabajadores ficticios. Te pide que elijas contraseñas de al menos 15 caracteres para **ana** (cajero), **mateo** (mesero), **camila** (chef) y **lucia** (administradora). Ejecutarlo otra vez conserva las cuentas existentes. Usa el modo de navegación privada u otro perfil del navegador para comparar dos cuentas a la vez.

Configura una `DJANGO_SECRET_KEY` estable en `.env` antes de trabajar durante varias sesiones. Genera su valor con `python -c 'import secrets; print(secrets.token_urlsafe(50))'`. Para entrar como David, genera una clave de cifrado con `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`, guárdala como `SAFARI_MFA_KEY` en `.env` y ejecuta `python manage.py configurar_mfa lucia` desde otra terminal activada. Ingresa el secreto que muestra el comando en tu aplicación de autenticación e inicia sesión con el código de seis dígitos. Si el servidor estaba abierto, reinícialo tras modificar `.env`. Las cuentas nuevas de Administración se habilitan con `python manage.py changepassword NOMBRE_DE_USUARIO`. Las cuentas con MFA requieren también el comando de registro del segundo factor.

Prueba **Ana → Caja → Abrir jornada común → Abrir mi caja** con un fondo ficticio. Después abre **Venta**, agrega una hamburguesa y una bebida y pulsa **Revisar y confirmar**. Elige **Retiro en barra** y **Venta**, pulsa **Continuar** y selecciona **Efectivo**. Ingresa $10.000 con el teclado de la derecha para comprobar un vuelto de $3.500 sobre un total de $6.500. Consulta el pedido desde **Entregas** o abre sesión como Camila y revisa la comanda. El botón **Actualizar pantalla** consulta el estado en el servidor. **Perfil** reúne los datos de la cuenta y el cierre de sesión.

Detén Django con **Ctrl+C** y PostgreSQL con `docker compose down`. El volumen conserva los datos. Si el puerto de PostgreSQL está ocupado, cambia `POSTGRES_PORT` en `.env` antes de iniciar Docker.

## Demostración local con tarjetas

Activa el modo académico desde la raíz de Safari POS:

```bash
export SAFARI_TERMINAL_DEMO=1
python manage.py migrate
python manage.py sembrar_safari
python manage.py runserver 127.0.0.1:8011
```

En un Mac con la demo preparada, haz doble clic en `Abrir-demo.command`. Se abrirá el navegador cuando la terminal esté disponible. Mantén abierta la ventana de Terminal mientras pruebas. Cambia de credencial con las flechas o deslizando el dedo sobre la tarjeta. Pulsa **Pasar tarjeta** para acercarla al lector.

La demostración usa una base SQLite local separada con datos ficticios y una segunda cuenta de caja. En la pantalla de espera, elige una tarjeta y confirma el primer acceso con su contraseña. Abre la jornada y registra el fondo inicial.

**Volver a espera** bloquea la terminal y conserva la caja del punto. Mientras la caja esté abierta y la terminal esté habilitada, las tarjetas operativas simulan el relevo. Cada cobro registra al operador activo. Administración siempre pide contraseña y código TOTP. El cajón se representa con una animación al registrar el fondo inicial y al confirmar un cobro en efectivo.

Para publicar la terminal de tarjetas, consulta la sección **Terminal de tarjetas en Vercel** de [Despliegue en Vercel y Neon](DESPLIEGUE.md).

## Guías del proyecto

- [Mapa de la aplicación](MAPA.md)
- [Modelo, diccionario y SQL](DATOS.md)
- [Pruebas y resultados](VALIDACION.md)
- [Despliegue en Vercel y Neon](DESPLIEGUE.md)
- [Revisión original de arquitectura y rúbrica](FASE-0.md)
- Informe editable en `../informe-evaluacion-3/`. En Overleaf, selecciona XeLaTeX e `informe.tex` como documento principal.
