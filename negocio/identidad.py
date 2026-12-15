"""Identidad, alcance y acceso al perfil."""
import hmac
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .contratos import Actor, Perfil, Sesion
from .errores import texto
from .models import LimiteAcceso, Punto, Usuario

PERMISOS = {
    "catalogo": {"cajero", "mesero", "admin"},
    "caja": {"cajero"},
    "preparar": {"cajero", "mesero"},
    "confirmar": {"cajero"},
    "mesas": {"cajero", "mesero"},
    "cocina": {"chef"},
    "barra": {"cajero"},
    "comprobante": {"cajero", "admin"},
    "administrar": {"admin"},
    "perfil": {"cajero", "mesero", "admin"},
    "contexto": {"cajero", "mesero", "chef", "admin"},
}


def actor_de(usuario):
    return Actor(usuario.pk, usuario.rol, tuple(usuario.puntos.filter(activo=True).values_list("pk", flat=True)))


def mfa_necesario(usuario):
    if usuario.rol == "admin":
        return True
    cuenta_exenta = settings.MFA_EXEMPT_ACCOUNT
    if cuenta_exenta and usuario.username.lower() == cuenta_exenta:
        return False
    return bool(usuario.semilla_mfa) or settings.MFA_LOCAL or not (settings.LOCAL or settings.TERMINAL_DEMO)


def cifrador_mfa():
    from cryptography.fernet import Fernet
    return Fernet(settings.MFA_ENCRYPTION_KEY.encode())


def _verificar_mfa(usuario, codigo, instante):
    if not mfa_necesario(usuario):
        return True
    if not settings.MFA_ENCRYPTION_KEY or not usuario.semilla_mfa or len(codigo or "") != 6 or not codigo.isascii() or not codigo.isdigit():
        return False
    import pyotp

    totp = pyotp.TOTP(cifrador_mfa().decrypt(usuario.semilla_mfa.encode()).decode())
    paso = int(instante.timestamp()) // 30
    for actual in (paso - 1, paso, paso + 1):
        if actual > usuario.ultimo_totp and hmac.compare_digest(totp.generate_otp(actual), codigo):
            usuario.ultimo_totp = actual
            usuario.save(update_fields=["ultimo_totp"])
            return True
    return False


def iniciar_sesion(cuenta: str, contrasena: str, origen: str, comprobante_mfa: str | None = None) -> Sesion:
    """Valida credenciales, aplica límites y verifica TOTP cuando corresponde."""
    cuenta = cuenta.strip().lower()
    ahora = timezone.now()
    ventana = timedelta(minutes=15)
    claves = [
        hmac.digest(settings.SECRET_KEY.encode(), f"cuenta:{cuenta}".encode(), "sha256").hex(),
        hmac.digest(settings.SECRET_KEY.encode(), f"origen:{origen}".encode(), "sha256").hex(),
    ]
    sesion = None
    with transaction.atomic():
        limites = [LimiteAcceso.objects.select_for_update().get_or_create(clave=clave, defaults={"inicio": ahora})[0]
                   for clave in sorted(claves)]
        if any(limite.bloqueado_hasta and limite.bloqueado_hasta > ahora for limite in limites):
            raise PermissionDenied("Acceso temporalmente bloqueado. Intenta más tarde.")
        Usuario.objects.select_for_update().filter(username=cuenta).first()
        usuario = authenticate(username=cuenta, password=contrasena)
        if (usuario and usuario.is_active and _verificar_mfa(usuario, comprobante_mfa, ahora)):
            limite_cuenta = next(item for item in limites if item.clave == claves[0])
            limite_cuenta.delete()
            actor = actor_de(usuario)
            sesion = Sesion(actor.usuario_id, actor.rol, actor.puntos_ids, ahora + timedelta(hours=8))
        else:
            for limite in limites:
                if ahora - limite.inicio >= ventana:
                    limite.inicio, limite.fallos, limite.bloqueado_hasta = ahora, 0, None
                limite.fallos += 1
                umbral = 5
                if limite.fallos >= umbral:
                    limite.bloqueado_hasta = ahora + ventana
                limite.save()
    if not sesion:
        raise PermissionDenied("No se pudo iniciar sesión con los datos ingresados.")
    return sesion


def cerrar_sesion(sesion_id: str) -> None:
    """Elimina en servidor la sesión vigente."""
    from django.contrib.sessions.backends.db import SessionStore
    SessionStore().delete(sesion_id)


def exigir_permiso(actor: Actor, permiso: str, punto_id: int | None = None, objeto_id: int | None = None) -> None:
    """Deniega acciones fuera del rol, punto activo o alcance del recurso.

    Los servicios cargan los objetos por ID y pasan su punto real a esta función.
    El ID opcional identifica el recurso en la llamada del servicio.
    """
    if actor.rol not in PERMISOS.get(permiso, ()):
        raise PermissionDenied("Tu perfil no tiene permiso para esta operación.")
    if punto_id is not None and (actor.rol != "admin" and punto_id not in actor.puntos_ids
                                 or not Punto.objects.filter(pk=punto_id, activo=True).exists()):
        raise PermissionDenied("El punto de atención está fuera de tu alcance.")


def actualizar_nombre(actor: Actor, nombre: str) -> Perfil:
    """Edita el nombre de la cuenta propia y conserva sus permisos."""
    exigir_permiso(actor, "perfil")
    usuario = Usuario.objects.get(pk=actor.usuario_id, is_active=True)
    usuario.nombre = texto(nombre, 90)
    usuario.save(update_fields=["nombre"])
    return Perfil(usuario.pk, usuario.username, usuario.nombre, usuario.rol, actor.puntos_ids)


def revocar_sesiones(usuario_id):
    Usuario.objects.filter(pk=usuario_id).update(version_sesion=F("version_sesion") + 1)
