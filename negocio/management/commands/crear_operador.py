"""Alta del administrador inicial en un entorno recién migrado."""
import re
from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from negocio.models import Usuario


class Command(BaseCommand):
    help = "Crea un administrador de operación con contraseña validada y MFA pendiente."

    def add_arguments(self, parser):
        parser.add_argument("cuenta")
        parser.add_argument("--nombre", required=True)

    def handle(self, *args, **options):
        cuenta = options["cuenta"].lower().strip()
        nombre = options["nombre"].strip()
        if not re.fullmatch(r"[a-z0-9._-]{1,90}", cuenta) or not 1 <= len(nombre) <= 90:
            raise CommandError("Cuenta o nombre inválido.")
        if Usuario.objects.filter(username=cuenta).exists():
            raise CommandError("La cuenta ya existe.")
        clave = getpass("Contraseña de operación: ")
        if clave != getpass("Repite la contraseña: "):
            raise CommandError("Las contraseñas no coinciden.")
        usuario = Usuario(username=cuenta, nombre=nombre, rol="admin")
        try:
            validate_password(clave, usuario)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        usuario.set_password(clave)
        usuario.save()
        self.stdout.write("Cuenta creada. Completa su segundo factor con configurar_mfa.")
