"""Acceso temporal al pedido y avisos Web Push al finalizar cocina."""
import base64
import json
import logging
import re
from datetime import timedelta
from functools import lru_cache
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from py_vapid import Vapid, VapidException
from pywebpush import WebPushException, webpush
from requests import RequestException, Session

from . import models as db
from .errores import OperacionInvalida

VIGENCIA = timedelta(hours=24)
MAX_AVISOS = 3
logger = logging.getLogger(__name__)


def token_comprobante(ticket):
    return salted_hmac("safari.seguimiento", f"{ticket.folio}:{ticket.pedido.clave}", algorithm="sha256").hexdigest()[:32]


def enlace_comprobante(ticket, nombre="seguimiento"):
    return reverse(nombre, kwargs={"folio": ticket.folio, "token": token_comprobante(ticket)})


def estado_pedido(pedido):
    if pedido.estado == "anulado":
        return "anulado"
    if pedido.entrega_completa:
        return "entregado"
    comanda = pedido.tickets.filter(destino="cocina").values_list("listo").first()
    if comanda is None or comanda[0]:
        return "listo"
    return "preparando"


@lru_cache(maxsize=4)
def _vapid(clave, contacto):
    if not clave or not re.fullmatch(r"mailto:[^\s@]+@[^\s@]+\.[^\s@]+", contacto):
        return None
    try:
        return Vapid.from_string(clave)
    except (ValueError, VapidException):
        logger.error("La clave VAPID de Safari no es válida.")
        return None


def clave_publica_push():
    vapid = _vapid(settings.SAFARI_PUSH_PRIVATE_KEY, settings.SAFARI_PUSH_CONTACT)
    if vapid is None:
        return ""
    publica = vapid.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(publica).decode().rstrip("=")


def _endpoint_permitido(endpoint):
    if (not isinstance(endpoint, str) or len(endpoint) > 1024
            or not endpoint.isascii() or not endpoint.isprintable() or any(letra.isspace() for letra in endpoint)):
        return False
    try:
        url = urlsplit(endpoint)
        host = url.hostname
    except ValueError:
        return False
    if url.scheme != "https" or not host or url.netloc != host or url.query or url.fragment:
        return False
    if host == "fcm.googleapis.com":
        return re.fullmatch(r"/(?:fcm/send|wp)/[A-Za-z0-9_:=.-]+", url.path) is not None
    if host == "updates.push.services.mozilla.com":
        return re.fullmatch(r"/wpush/v2/[A-Za-z0-9_-]+", url.path) is not None
    return host.endswith(".push.apple.com") and len(url.path) > 1


def _bytes_clave(valor, longitud):
    if not isinstance(valor, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", valor):
        raise ValueError
    datos = base64.urlsafe_b64decode(valor + "=" * (-len(valor) % 4))
    if len(datos) != longitud:
        raise ValueError
    return datos


def validar_suscripcion(datos):
    try:
        endpoint = datos["endpoint"]
        claves = datos["keys"]
        publica, auth = claves["p256dh"], claves["auth"]
        if not _endpoint_permitido(endpoint) or len(publica) != 87 or len(auth) != 22:
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _bytes_clave(publica, 65))
        _bytes_clave(auth, 16)
    except (KeyError, TypeError, ValueError):
        raise OperacionInvalida("El navegador no proporcionó una suscripción compatible.") from None
    return endpoint, publica, auth


class _SesionPush(Session):
    def request(self, method, url, **kwargs):
        # El servidor solo entrega avisos a los proveedores de Web Push admitidos.
        if not _endpoint_permitido(url):
            raise ValueError("Destino Web Push no admitido.")
        kwargs["allow_redirects"] = False
        return super().request(method, url, **kwargs)


def enviar_avisos(pedido_id):
    vapid = _vapid(settings.SAFARI_PUSH_PRIVATE_KEY, settings.SAFARI_PUSH_CONTACT)
    if vapid is None:
        return
    avisos = db.AvisoPedido.objects.filter(pedido_id=pedido_id).order_by("pk")
    destinatarios = list(avisos)
    if not destinatarios:
        return
    pedido = db.Pedido.objects.select_related("punto").get(pk=pedido_id)
    if pedido.estado != "confirmado" or pedido.entrega_completa or timezone.now() - pedido.confirmado >= VIGENCIA:
        avisos.delete()
        return

    cuerpo = (f"Puedes retirarlo en barra · {pedido.punto.nombre}." if pedido.modalidad == "retiro"
              else "Cocina terminó tu pedido. Te lo llevaremos a la mesa.")
    with _SesionPush() as sesion:
        for aviso in destinatarios:
            mensaje = json.dumps({"titulo": f"Tu pedido #{pedido_id} está listo", "cuerpo": cuerpo,
                                   "ruta": aviso.ruta, "pedido": pedido_id})
            _enviar_aviso(sesion, aviso, mensaje, vapid)
            aviso.delete()


def _enviar_aviso(sesion, aviso, mensaje, vapid):
    """Reintenta una vez un fallo transitorio. Nunca registra el enlace ni las claves."""
    for intento in (1, 2):
        try:
            webpush({"endpoint": aviso.endpoint, "keys": {"p256dh": aviso.p256dh, "auth": aviso.auth}},
                    data=mensaje, vapid_private_key=vapid, vapid_claims={"sub": settings.SAFARI_PUSH_CONTACT},
                    requests_session=sesion, timeout=3, ttl=600, headers={"Urgency": "high"})
            logger.info("Web Push aceptado para el pedido %s.", aviso.pedido_id)
            return
        except WebPushException as error:
            estado = error.response.status_code if error.response is not None else None
            reintentar = estado in {408, 500, 502, 503, 504} and "Retry-After" not in error.response.headers
            motivo = estado or "sin respuesta"
        except (RequestException, VapidException, ValueError) as error:
            reintentar = isinstance(error, RequestException)
            motivo = type(error).__name__
        logger.warning("Web Push falló para el pedido %s (intento %s, %s).", aviso.pedido_id, intento, motivo)
        if not reintentar:
            return
