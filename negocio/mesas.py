"""Ocupación y traslado de mesas con historial."""
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.utils import timezone

from . import models as db
from .auditoria import registrar_evento
from .contratos import Actor, MesaEstado
from .errores import Conflicto
from .identidad import exigir_permiso


def listar_mesas(actor: Actor, punto_id: int) -> tuple[MesaEstado, ...]:
    """Devuelve las mesas vigentes y su ocupación activa en el punto."""
    exigir_permiso(actor, "mesas", punto_id)
    ocupacion = db.Ocupacion.objects.filter(mesa_id=OuterRef("pk")).order_by("-desde", "-pk")
    mesas = db.Mesa.objects.filter(punto_id=punto_id, activo=True).annotate(
        ultima_desde=Subquery(ocupacion.values("desde")[:1]),
        ultima_hasta=Subquery(ocupacion.values("hasta")[:1]),
        ultimo_pedido=Subquery(ocupacion.values("pedido_id")[:1]),
    ).order_by("codigo")
    return tuple(MesaEstado(m.pk, m.codigo, m.ultimo_pedido if m.ultima_hasta is None else None,
                           m.ultima_desde, m.ultima_hasta) for m in mesas)


def mesa_disponible(punto_id, mesa_id, bloqueo=False):
    mesas = db.Mesa.objects.select_for_update(of=("self",)) if bloqueo else db.Mesa.objects
    mesa = mesas.filter(pk=mesa_id, punto_id=punto_id, activo=True, punto__mesas=True).first()
    if not mesa or db.Ocupacion.objects.filter(mesa=mesa, hasta__isnull=True).exists():
        raise Conflicto("Selecciona una mesa disponible del punto.")
    return mesa


@transaction.atomic
def asignar_mesa(actor: Actor, pedido_id: int, mesa_id: int) -> MesaEstado:
    """Asigna mesa a borrador como intención o ocupa la mesa de un pedido confirmado."""
    pedido = db.Pedido.objects.select_for_update().get(pk=pedido_id)
    exigir_permiso(actor, "mesas", pedido.punto_id)
    if pedido.estado == "anulado" or pedido.modalidad != "mesa":
        raise Conflicto("El pedido no admite una mesa.")
    mesa = mesa_disponible(pedido.punto_id, mesa_id, bloqueo=True)
    if pedido.estado == "borrador":
        pedido.mesa_prevista = mesa
        pedido.save(update_fields=["mesa_prevista", "actualizado"])
        return MesaEstado(mesa.pk, mesa.codigo, None)
    if pedido.ocupaciones.filter(hasta__isnull=True).exists():
        raise Conflicto("El pedido ya tiene una mesa.")
    db.Ocupacion.objects.create(pedido=pedido, mesa=mesa, asignada_por_id=actor.usuario_id)
    registrar_evento(actor, timezone.now(), "mesa_asignada", "pedido", pedido.pk, {"mesa": mesa.pk})
    return MesaEstado(mesa.pk, mesa.codigo, pedido.pk)


@transaction.atomic
def trasladar_mesa(actor: Actor, pedido_id: int, destino_id: int) -> MesaEstado:
    """Traslada una ocupación confirmada dentro del mismo punto."""
    pedido = db.Pedido.objects.select_for_update().get(pk=pedido_id, estado="confirmado")
    exigir_permiso(actor, "mesas", pedido.punto_id)
    origen = pedido.ocupaciones.filter(hasta__isnull=True).first()
    if not origen:
        raise Conflicto("El pedido carece de una ocupación activa.")
    list(db.Mesa.objects.select_for_update().filter(pk__in=[origen.mesa_id, destino_id]).order_by("id"))
    mesa = mesa_disponible(pedido.punto_id, destino_id)
    origen.hasta = timezone.now()
    origen.save(update_fields=["hasta"])
    db.Ocupacion.objects.create(pedido=pedido, mesa=mesa, asignada_por_id=actor.usuario_id)
    registrar_evento(actor, origen.hasta, "mesa_trasladada", "pedido", pedido.pk, {"mesa": mesa.pk})
    return MesaEstado(mesa.pk, mesa.codigo, pedido.pk)


@transaction.atomic
def liberar_mesa(actor: Actor, pedido_id: int) -> MesaEstado:
    """Libera tras salida del cliente y entrega completa, preservando historial."""
    pedido = db.Pedido.objects.select_for_update().get(pk=pedido_id, estado="confirmado")
    exigir_permiso(actor, "mesas", pedido.punto_id)
    if not pedido.entrega_completa:
        raise Conflicto("El pedido todavía tiene productos pendientes.")
    ocupacion = pedido.ocupaciones.select_related("mesa").get(hasta__isnull=True)
    ocupacion.hasta = timezone.now()
    ocupacion.save(update_fields=["hasta"])
    registrar_evento(actor, ocupacion.hasta, "mesa_liberada", "pedido", pedido.pk, {"mesa": ocupacion.mesa_id})
    return MesaEstado(ocupacion.mesa_id, ocupacion.mesa.codigo, None)
