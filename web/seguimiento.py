"""Comprobante y seguimiento público, limitado al pedido del enlace."""
import json
import re

import qrcode
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from qrcode.image.svg import SvgPathFillImage

from negocio import models as db
from negocio.seguimiento import (MAX_AVISOS, VIGENCIA, clave_publica_push, enlace_comprobante,
                                 estado_pedido, token_comprobante, validar_suscripcion)


def _comprobante(folio, token):
    if not re.fullmatch(r"[1-9][0-9]{0,14}-COMPROBANTE", folio) or not re.fullmatch(r"[0-9a-f]{32}", token):
        raise Http404
    ticket = get_object_or_404(
        db.Ticket.objects.select_related("pedido__punto", "pedido__mesa_prevista", "pedido__cobro"),
        folio=folio, destino="comprobante", pedido__naturaleza="venta",
        pedido__confirmado__gt=timezone.now() - VIGENCIA,
    )
    if not constant_time_compare(token, token_comprobante(ticket)):
        raise Http404
    return ticket


def datos_comprobante(ticket):
    pedido = ticket.pedido
    return {"folio": ticket.folio, "numero": pedido.pk, "fecha": pedido.confirmado,
            "punto": pedido.punto.nombre, "mesa": pedido.mesa_prevista.codigo if pedido.mesa_prevista else "",
            "medio": pedido.cobro.get_medio_display(), "total": ticket.contenido["total_clp"],
            "lineas": ticket.contenido["lineas"], "enlace": enlace_comprobante(ticket),
            "qr": enlace_comprobante(ticket, "seguimiento-qr")}


def _estado(pedido):
    estado = estado_pedido(pedido)
    titulos = {"preparando": "En preparación", "listo": "¡Tu pedido está listo!",
               "entregado": "Pedido entregado", "anulado": "Pedido anulado"}
    pasos = {
        "preparando": "Cocina está preparando tu pedido. Aquí podrás ver cuando esté listo.",
        "listo": (f"Puedes retirarlo en barra · {pedido.punto.nombre}." if pedido.modalidad == "retiro"
                  else "El equipo del restaurante lo llevará a tu mesa."),
        "entregado": "Gracias por visitar Parque Safari.",
        "anulado": "Si tienes dudas, consulta en el punto de venta.",
    }
    return {"estado": estado, "titulo": titulos[estado], "mensaje": pasos[estado]}


@never_cache
@require_safe
def pedido(request, folio, token):
    ticket = _comprobante(folio, token)
    situacion = _estado(ticket.pedido)
    respuesta = render(request, "web/seguimiento.html", {
        "comprobante": datos_comprobante(ticket), "situacion": situacion,
        "ruta_estado": reverse("seguimiento-estado", kwargs={"folio": folio, "token": token}),
        "ruta_avisos": reverse("seguimiento-avisos", kwargs={"folio": folio, "token": token}),
        "clave_push": clave_publica_push() if situacion["estado"] == "preparando" else "",
    })
    respuesta.headers["Referrer-Policy"] = "no-referrer"
    respuesta.headers["X-Robots-Tag"] = "noindex, nofollow"
    return respuesta


@never_cache
@require_safe
def estado(request, folio, token):
    return JsonResponse(_estado(_comprobante(folio, token).pedido))


@never_cache
@require_safe
def qr(request, folio, token):
    ticket = _comprobante(folio, token)
    url = request.build_absolute_uri(enlace_comprobante(ticket))
    imagen = qrcode.make(url, error_correction=qrcode.constants.ERROR_CORRECT_M, image_factory=SvgPathFillImage)
    return HttpResponse(imagen.to_string(), content_type="image/svg+xml")


@never_cache
@require_safe
def worker(request):
    return render(request, "web/seguimiento-worker.js", content_type="application/javascript")


@never_cache
@require_POST
def suscribir(request, folio, token):
    ticket = _comprobante(folio, token)
    if not clave_publica_push():
        return JsonResponse({"error": "Los avisos aún no están disponibles."}, status=503)
    try:
        if request.content_type != "application/json":
            raise ValueError
        endpoint, publica, auth = validar_suscripcion(json.loads(request.body))
    except (ValueError, ValidationError, RequestDataTooBig, RecursionError):
        return JsonResponse({"error": "Este navegador no pudo activar los avisos."}, status=400)

    with transaction.atomic():
        pedido = db.Pedido.objects.select_for_update().get(pk=ticket.pedido_id)
        situacion = _estado(pedido)
        if situacion["estado"] != "preparando":
            return JsonResponse(situacion)
        existentes = pedido.avisos
        if existentes.count() >= MAX_AVISOS and not existentes.filter(endpoint=endpoint).exists():
            return JsonResponse({"error": "Este pedido ya tiene varios dispositivos registrados."}, status=409)
        existentes.update_or_create(endpoint=endpoint, defaults={
            "p256dh": publica, "auth": auth, "ruta": reverse("seguimiento", kwargs={"folio": folio, "token": token}),
        })
    db.AvisoPedido.objects.filter(creado__lt=timezone.now() - VIGENCIA).delete()
    return JsonResponse(situacion)
