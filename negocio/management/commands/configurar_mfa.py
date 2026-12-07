"""Registra o rota un segundo factor desde la terminal de soporte."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from negocio.identidad import cifrador_mfa, revocar_sesiones
from negocio.models import Usuario


class Command(BaseCommand):
    help = "Crea o rota el secreto TOTP de una cuenta y revoca sus sesiones."

    def add_arguments(self, parser):
        parser.add_argument("cuenta")
        parser.add_argument("--rotar", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        import pyotp

        if not settings.MFA_ENCRYPTION_KEY:
            raise CommandError("Configura SAFARI_MFA_KEY antes de registrar un segundo factor.")
        try:
            cifrador = cifrador_mfa()
        except ValueError as error:
            raise CommandError("SAFARI_MFA_KEY debe ser una clave Fernet.") from error
        cuenta = options["cuenta"].strip().lower()
        usuario = Usuario.objects.select_for_update().filter(username=cuenta, is_active=True).first()
        if not usuario:
            raise CommandError("Cuenta activa inexistente.")
        if usuario.semilla_mfa and not options["rotar"]:
            raise CommandError("La cuenta ya tiene segundo factor. Usa --rotar para reemplazarlo.")
        semilla = pyotp.random_base32()
        usuario.semilla_mfa = cifrador.encrypt(semilla.encode()).decode()
        usuario.ultimo_totp = -1
        usuario.save(update_fields=["semilla_mfa", "ultimo_totp"])
        revocar_sesiones(usuario.pk)
        self.stdout.write(f"Ingresa esta clave en tu aplicación de autenticación: {semilla}")
        self.stdout.write("Tipo: basado en tiempo, 6 dígitos, 30 segundos. Conserva la clave en privado.")
