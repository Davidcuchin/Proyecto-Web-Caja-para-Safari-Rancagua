"""Prepara catálogos y perfiles ficticios para la demostración."""
from getpass import getpass

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from negocio import models as db


class Command(BaseCommand):
    help = "Carga puntos, catálogo y cuentas de práctica en el entorno local o en la demostración."

    def handle(self, *args, **options):
        if not (settings.LOCAL or settings.TERMINAL_DEMO):
            raise CommandError("La carga de ejemplo requiere el entorno local o una base de demostración.")
        nombres = {"ana": ("Ana", "cajero"), "mateo": ("Mateo", "mesero"),
                   "camila": ("Camila", "chef"), "lucia": ("David", "admin")}
        if settings.TERMINAL_DEMO:
            nombres["pedro"] = ("Pedro", "cajero")
        credenciales = {}
        for cuenta, (nombre, rol) in nombres.items():
            if db.Usuario.objects.filter(username=cuenta).exists():
                continue
            clave = getpass(f"Contraseña de práctica para {cuenta} · {rol}: ")
            try:
                validate_password(clave, db.Usuario(username=cuenta, nombre=nombre, first_name=nombre))
            except ValidationError as error:
                raise CommandError(" ".join(error.messages)) from None
            credenciales[cuenta] = clave

        with transaction.atomic():
            if settings.TERMINAL_DEMO:
                db.Usuario.objects.filter(username="lucia", nombre="Lucía", rol="admin").update(nombre="David")
            restaurant, heladeria, actividades = (
                db.Punto.objects.get_or_create(nombre=nombre, defaults={"mesas": mesas})[0]
                for nombre, mesas in [("Restaurante", True), ("Heladería", False), ("Actividades", False)]
            )
            for codigo in ("A1", "A2", "A3", "B1", "B2", "B3"):
                db.Mesa.objects.get_or_create(codigo=codigo, punto=restaurant)
            for nombre, codigo in [("Sofía Rojas", "PS-011"), ("Tomás Vega", "PS-023")]:
                db.Trabajador.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre})
            productos = [
                ("Hamburguesa Safari", "elaborado", "hamburguesa.png", [(restaurant, 5000)]),
                ("Papas fritas", "elaborado", "papas.png", [(restaurant, 2000)]),
                ("Bebida", "terminado", "bebida.png", [(restaurant, 1500), (heladeria, 1500)]),
                ("Snack", "terminado", "snack.png", [(restaurant, 1000)]),
                ("Helado", "terminado", "helado.png", [(heladeria, 2500)]),
                ("Tirolesa", "actividad", "tirolesa.png", [(actividades, 6000)]),
            ]
            for nombre, tipo, imagen, ofertas in productos:
                producto = db.Producto.objects.filter(nombre=nombre, tipo=tipo).first()
                if not producto:
                    producto = db.Producto.objects.create(nombre=nombre, tipo=tipo, imagen=imagen)
                for punto, precio in ofertas:
                    db.Oferta.objects.get_or_create(producto=producto, punto=punto, defaults={"precio": precio})
            for cuenta, clave in credenciales.items():
                nombre, rol = nombres[cuenta]
                usuario = db.Usuario.objects.create_user(username=cuenta, password=clave, nombre=nombre, rol=rol)
                puntos = {"cajero": [restaurant, heladeria, actividades], "mesero": [restaurant], "chef": [restaurant]}
                usuario.puntos.set(puntos.get(rol, []))
        self.stdout.write(self.style.SUCCESS("Catálogos listos. Configura el segundo factor de lucia antes de ingresar."))
