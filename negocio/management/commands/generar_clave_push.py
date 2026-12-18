"""Genera una clave privada VAPID para las notificaciones web."""
from base64 import urlsafe_b64encode

from cryptography.hazmat.primitives.asymmetric import ec
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Genera el valor de SAFARI_PUSH_PRIVATE_KEY. La clave pública se deriva automáticamente."

    def handle(self, *args, **options):
        clave = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
        self.stdout.write(urlsafe_b64encode(clave.to_bytes(32, "big")).decode().rstrip("="))
