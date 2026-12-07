"""Emisión transaccional y acceso a documentos digitales."""
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from . import models as db
from .auditoria import registrar_evento
from .contratos import Actor, Destino, LineaTicket, Ticket
from .identidad import exigir_permiso

PERMISO_POR_DESTINO = {"cocina": "cocina", "barra": "barra", "comprobante": "comprobante"}


def documento(ticket):
    return Ticket(ticket.folio, ticket.pedido_id, ticket.destino, ticket.creado, bool(ticket.listo),
                  ticket.contenido["version"], tuple(LineaTicket(**fila) for fila in ticket.contenido["lineas"]),
                  ticket.contenido.get("total_clp"))


@transaction.atomic
def generar_tickets(actor: Actor, pedido_id: int) -> tuple[Ticket, ...]:
    """Crea instantáneas por destino dentro de la confirmación del pedido."""
    pedido = db.Pedido.objects.select_for_update().get(pk=pedido_id, estado="confirmado")
    exigir_permiso(actor, "confirmar", pedido.punto_id)
    destinos = {"comprobante": []}
    for linea in pedido.lineas.all():
        destino = "cocina" if linea.tipo == "elaborado" else "barra"
        detalle = {"nombre": linea.nombre, "cantidad": linea.cantidad, "observacion": linea.observacion}
        if linea.preparaciones:
            destinos.setdefault(destino, []).extend({"nombre": linea.nombre, **p} for p in linea.preparaciones)
        else:
            destinos.setdefault(destino, []).append(detalle)
        destinos["comprobante"].append({**detalle, "importe_clp": linea.cantidad * linea.precio})
    tickets = []
    for destino, lineas in destinos.items():
        contenido = {"version": 1, "lineas": lineas}
        if destino == "comprobante":
            contenido["total_clp"] = pedido.total
        ticket, _ = db.Ticket.objects.get_or_create(pedido=pedido, destino=destino, defaults={
            "folio": f"{pedido.pk}-{destino.upper()}", "contenido": contenido,
        })
        tickets.append(documento(ticket))
    return tuple(tickets)


def consultar_tickets(actor: Actor, punto_id: int, destino: Destino, pedido_id: int | None = None,
                      *, cola_cocina: bool = False) -> tuple[Ticket, ...]:
    """Devuelve documentos del punto con acceso verificado según su destino."""
    exigir_permiso(actor, PERMISO_POR_DESTINO.get(destino, ""), punto_id)
    filas = db.Ticket.objects.filter(pedido__punto_id=punto_id, destino=destino)
    if destino != "comprobante":
        filas = filas.filter(pedido__estado="confirmado")
    if pedido_id:
        filas = filas.filter(pedido_id=pedido_id)
    if cola_cocina:
        historial = filas.filter(listo__isnull=False).order_by("-creado", "-pk").values("pk")[:200]
        cola = filas.filter(Q(listo__isnull=True) | Q(pk__in=historial))
        return tuple(documento(t) for t in cola.order_by(F("listo").desc(nulls_first=True), "creado", "pk"))
    return tuple(documento(ticket) for ticket in filas.order_by("-creado")[:300])


@transaction.atomic
def copiar_comprobante(actor: Actor, folio: str) -> Ticket:
    """Audita y devuelve la instantánea existente con su folio original."""
    exigir_permiso(actor, "comprobante")
    ticket = db.Ticket.objects.select_related("pedido").get(folio=folio, destino="comprobante")
    exigir_permiso(actor, "comprobante", None if actor.rol == "admin" else ticket.pedido.punto_id)
    registrar_evento(actor, timezone.now(), "copia_comprobante", "pedido", ticket.pedido_id, {"folio": ticket.folio})
    return documento(ticket)
