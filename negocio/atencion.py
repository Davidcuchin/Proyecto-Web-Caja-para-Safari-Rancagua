"""Preparación y entrega con control de cantidades."""
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from . import models as db
from .auditoria import registrar_evento
from .contratos import Actor, Entrega, LineaAtencion, PedidoAtencion, Ticket
from .errores import Conflicto, entero
from .identidad import exigir_permiso
from .seguimiento import enviar_avisos
from .tickets import documento


@transaction.atomic
def marcar_preparado(actor: Actor, folio_cocina: str) -> Ticket:
    """Marca una comanda existente como lista para el chef del punto."""
    exigir_permiso(actor, "cocina")
    inicial = db.Ticket.objects.get(folio=folio_cocina, destino="cocina")
    pedido = db.Pedido.objects.select_for_update().get(pk=inicial.pedido_id, estado="confirmado")
    exigir_permiso(actor, "cocina", pedido.punto_id)
    ticket = db.Ticket.objects.select_for_update().get(pk=inicial.pk)
    if not ticket.listo:
        ticket.listo = timezone.now()
        ticket.save(update_fields=["listo"])
        registrar_evento(actor, ticket.listo, "cocina_lista", "pedido", pedido.pk, {"folio": ticket.folio})
        if pedido.naturaleza == "venta":
            def notificar_pedido_listo():
                enviar_avisos(pedido.pk)

            transaction.on_commit(notificar_pedido_listo, robust=True)
    return documento(ticket)


def pedidos_para_entregas(actor: Actor, punto_id: int):
    """Devuelve todos los pendientes y el historial reciente del punto."""
    exigir_permiso(actor, "barra", punto_id)
    pedidos = db.Pedido.objects.filter(punto_id=punto_id, estado="confirmado")
    historial = pedidos.filter(entrega_completa__isnull=False).order_by("-confirmado", "-pk").values("pk")[:200]
    cola = pedidos.filter(Q(entrega_completa__isnull=True) | Q(pk__in=historial))
    return cola.prefetch_related("lineas", "tickets").order_by(
        F("entrega_completa").desc(nulls_first=True), "confirmado", "pk",
    )


def listar_entregas(actor: Actor, punto_id: int) -> tuple[PedidoAtencion, ...]:
    """Consulta líneas y saldos de pedidos confirmados para el cajero."""
    filas = list(pedidos_para_entregas(actor, punto_id).select_related("mesa_prevista"))
    mesas = dict(db.Ocupacion.objects.filter(pedido__in=filas, hasta__isnull=True).values_list("pedido_id", "mesa__codigo"))
    return tuple(PedidoAtencion(p.pk, p.modalidad, mesas.get(p.pk, p.mesa_prevista.codigo if p.mesa_prevista else None), p.confirmado,
        tuple(LineaAtencion(l.pk, l.nombre, "cocina" if l.tipo == "elaborado" else "barra",
            l.cantidad, l.cantidad - l.entregado, l.observacion) for l in p.lineas.all()),
        tuple(t.folio for t in p.tickets.all())) for p in filas)


@transaction.atomic
def registrar_entrega(actor: Actor, linea_id: int, cantidad: int) -> Entrega:
    """Registra la entrega parcial, serializada con otras entregas y la anulación."""
    exigir_permiso(actor, "barra")
    cantidad = entero(cantidad, 1, 999)
    pedido_id = db.Linea.objects.values_list("pedido_id", flat=True).get(pk=linea_id)
    pedido = db.Pedido.objects.select_for_update().get(pk=pedido_id, estado="confirmado")
    exigir_permiso(actor, "barra", pedido.punto_id)
    linea = pedido.lineas.select_for_update().get(pk=linea_id)
    saldo = linea.cantidad - linea.entregado
    if cantidad > saldo:
        raise Conflicto("La cantidad supera el saldo pendiente.")
    linea.entregado += cantidad
    linea.save(update_fields=["entregado"])
    evento = db.Entrega.objects.create(linea=linea, actor_id=actor.usuario_id, cantidad=cantidad)
    if not pedido.lineas.filter(entregado__lt=F("cantidad")).exists():
        pedido.entrega_completa = evento.creado
        pedido.save(update_fields=["entrega_completa"])
    registrar_evento(actor, evento.creado, "entrega_registrada", "pedido", pedido.pk, {"cantidad": cantidad})
    return Entrega(linea.pk, cantidad, saldo - cantidad, pedido.entrega_completa)
