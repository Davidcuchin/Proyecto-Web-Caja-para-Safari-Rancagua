# Parque Safari Rancagua | Punto de venta

Propuesta académica desarrollada en INACAP para agilizar la atención, gestionar las ventas y mejorar la trazabilidad de las operaciones de Parque Safari Rancagua.

**[Acceder a la demostración web](https://proyecto-web-caja-para-safari-ranca-eta.vercel.app/)**

## Funcionalidades principales

- Catálogo táctil, ventas, mesas y gestión de pedidos en cocina.
- Apertura, arqueo y cierre de caja con registro del operador.
- Tarjetas de identificación simuladas, perfiles de acceso y autenticación de dos factores para administración.
- Menú mediante QR, preparación anticipada del pedido y seguimiento desde el comprobante.
- Reportes administrativos, auditoría de operaciones y control de permisos.

## Tecnologías

Django, Python, PostgreSQL, HTML, CSS y JavaScript. Despliegue en Vercel, base de datos en Neon y entorno local con Docker. La demostración local utiliza SQLite.

## Demostración local

Con Python instalado:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export VERCEL=0 SAFARI_PRODUCTION=0 SAFARI_TERMINAL_DEMO=1
python manage.py migrate
python manage.py sembrar_safari
python manage.py runserver 127.0.0.1:8011
```

Abre [la terminal local](http://127.0.0.1:8011/terminal/). El sembrado solicita crear contraseñas de práctica; para el perfil administrador se debe configurar el segundo factor con una clave Fernet propia en `SAFARI_MFA_KEY` y el comando `python manage.py configurar_mfa lucia`.

El sistema es un prototipo académico con datos ficticios: el lector de tarjetas, el cajón físico y los comprobantes se simulan.

**Autor:** David González González.
