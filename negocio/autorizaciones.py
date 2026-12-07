"""Precios especiales y anulaciones con actor y trazabilidad."""
from django.db import transaction
from django.utils import timezone

from . import models as db
from .auditoria import registrar_evento
from .contratos import Actor, Solicitud
from .errores import Conflicto, entero, texto
from .identidad import exigir_permiso


def datos_solicitud(s):
    return Solicitud(s.pk, s.clase, s.estado, s.pedido.punto_id, s.pedido_id, s.solicitante_id, s.motivo,
                     s.creado, s.oferta_id, s.cantidad, s.precio)


@transaction.atomic
def solicitar_precio(actor: Actor, borrador_id: int, oferta_id: int, cantidad: int, precio_clp: int, motivo: str) -> Solicitud:
    """Solicita un precio alternativo para la composición vigente del borrador."""
    exigir_permiso(actor, "preparar")
    pedido = db.Pedido.objects.select_for_update().get(pk=borrador_id, estado="borrador")
    exigir_permiso(actor, "preparar", pedido.punto_id)
    precio = entero(precio_clp, maximo=999999999)
    linea = pedido.lineas.select_related("oferta").get(oferta_id=oferta_id)
    if (linea.cantidad != cantidad or linea.precio_original != linea.oferta.precio or precio == linea.oferta.precio
            or linea.producto_id != linea.oferta.producto_id or not linea.oferta.activo):
        raise Conflicto("La composición o el precio original cambiaron. Revisa el pedido.")
    if pedido.solicitudes.filter(oferta_id=oferta_id, estado__in=("pendiente", "aprobado")).exists():
        raise Conflicto("Ya existe una autorización vigente para la línea.")
    solicitud = pedido.solicitudes.create(clase="precio", oferta_id=oferta_id, producto_id=linea.producto_id,
        cantidad=cantidad, precio_original=linea.precio_original, precio=precio, solicitante_id=actor.usuario_id,
        motivo=texto(motivo))
    registrar_evento(actor, timezone.now(), "precio_solicitado", "solicitud", solicitud.pk, {"monto": precio})
    return datos_solicitud(solicitud)


@transaction.atomic
def solicitar_anulacion(actor: Actor, pedido_id: int, motivo: str) -> Solicitud:
    """Registra una solicitud por cajero del punto ante un pedido confirmado."""
    exigir_permiso(actor, "barra")
    pedido = db.Pedido.objects.select_for_update().get(pk=pedido_id, estado="confirmado")
    exigir_permiso(actor, "barra", pedido.punto_id)
    if pedido.solicitudes.filter(clase="anulacion", estado="pendiente").exists():
        raise Conflicto("La anulación ya está pendiente de autorización.")
    s = pedido.solicitudes.create(clase="anulacion", solicitante_id=actor.usuario_id, motivo=texto(motivo))
    registrar_evento(actor, timezone.now(), "anulacion_solicitada", "solicitud", s.pk, {})
    return datos_solicitud(s)


def listar_solicitudes(actor: Actor, punto_id: int | None = None) -> tuple[Solicitud, ...]:
    """Lista las solicitudes que administra el titular autenticado."""
    exigir_permiso(actor, "administrar", punto_id)
    filas = db.Solicitud.objects.select_related("pedido")
    if punto_id:
        filas = filas.filter(pedido__punto_id=punto_id)
    return tuple(datos_solicitud(s) for s in filas.order_by("-creado")[:300])


def _anular(actor, pedido, caja, ahora):
    if pedido.estado != "confirmado" or not caja.abierta:
        raise Conflicto("Se requiere un pedido confirmado y su caja abierta para revertirlo.")
    if pedido.naturaleza == "venta":
        cobro = pedido.cobro
        original = db.Movimiento.objects.get(cobro=cobro, clase="venta")
        db.Movimiento.objects.create(caja=caja, cobro=cobro, actor_id=actor.usuario_id, clase="reverso",
                                     importe=cobro.importe, reversa_a=original)
    pedido.estado = "anulado"
    pedido.save(update_fields=["estado", "actualizado"])
    pedido.ocupaciones.filter(hasta__isnull=True).update(hasta=ahora)
    registrar_evento(actor, ahora, "pedido_anulado", "pedido", pedido.pk, {"punto": pedido.punto_id, "monto": pedido.total})


@transaction.atomic
def resolver_solicitud(actor: Actor, solicitud_id: int, aprobar: bool, motivo_decision: str) -> Solicitud:
    """Decide una solicitud pendiente. La API exige reautenticación reciente."""
    exigir_permiso(actor, "administrar")
    inicial = db.Solicitud.objects.select_related("pedido").get(pk=solicitud_id)
    caja = None
    if inicial.clase == "anulacion" and aprobar:
        caja = db.Caja.objects.select_for_update().get(pk=inicial.pedido.caja_id)
    pedido = db.Pedido.objects.select_for_update().get(pk=inicial.pedido_id)
    s = db.Solicitud.objects.select_for_update().get(pk=solicitud_id)
    if s.estado != "pendiente":
        raise Conflicto("La solicitud ya fue resuelta.")
    ahora = timezone.now()
    s.estado = "aprobado" if aprobar else "rechazado"
    if aprobar and s.clase == "precio":
        oferta = db.Oferta.objects.select_for_update().get(pk=s.oferta_id)
        vigente = pedido.lineas.filter(oferta=oferta, cantidad=s.cantidad, producto_id=s.producto_id).exists()
        if (pedido.estado != "borrador" or not vigente or oferta.precio != s.precio_original
                or oferta.producto_id != s.producto_id or not oferta.activo or not oferta.producto.activo):
            s.estado = "vencido"
    if aprobar and s.clase == "anulacion":
        _anular(actor, pedido, caja, ahora)
    s.decidido, s.decidido_por_id, s.motivo_decision = ahora, actor.usuario_id, texto(motivo_decision)
    s.save(update_fields=["estado", "decidido", "decidido_por", "motivo_decision"])
    registrar_evento(actor, ahora, f"solicitud_{s.estado}", "solicitud", s.pk, {})
    return datos_solicitud(s)
