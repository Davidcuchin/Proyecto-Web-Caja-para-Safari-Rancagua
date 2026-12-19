"""Revisión, borradores y confirmación transaccional."""
import hashlib
import json
from dataclasses import asdict
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from . import fila, models as db
from .auditoria import registrar_evento
from .cajas import cajas_del_operador
from .contratos import (
    Actor, Borrador, Confirmacion, LineaEntrada, LineaRevisada, PagoDeclarado, PedidoEntrada, Preparacion, Revision,
)
from .errores import Conflicto, OperacionInvalida, entero
from .identidad import exigir_permiso
from .mesas import asignar_mesa, mesa_disponible
from .tickets import generar_tickets


def _huella(valor):
    return hashlib.sha256(json.dumps(valor, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _borrador(pedido):
    solicitudes = {s.oferta_id: s.pk for s in pedido.solicitudes.filter(clase="precio", estado="aprobado")}
    lineas = tuple(LineaEntrada(l.oferta_id, l.cantidad, l.observacion, solicitudes.get(l.oferta_id),
                               tuple(Preparacion(**p) for p in l.preparaciones)) for l in pedido.lineas.all())
    return Borrador(pedido.pk, pedido.creado_por_id, pedido.actualizado,
                    PedidoEntrada(pedido.punto_id, pedido.modalidad, pedido.naturaleza, lineas,
                                  pedido.mesa_prevista_id, pedido.trabajador_id, pedido.pk))


def listar_borradores(actor: Actor, punto_id: int) -> tuple[Borrador, ...]:
    """Lista borradores recuperables del punto autorizado."""
    exigir_permiso(actor, "preparar", punto_id)
    return tuple(_borrador(p) for p in db.Pedido.objects.filter(punto_id=punto_id, estado="borrador")
                 .prefetch_related("lineas", "solicitudes").order_by("-actualizado")[:150])


def _datos_pedido(pedido, *, completo, bloqueo=False):
    if pedido.naturaleza not in {"venta", "interno"} or pedido.modalidad not in {"retiro", "mesa"}:
        raise OperacionInvalida("La modalidad u operación no es válida.")
    if not 1 <= len(pedido.lineas) <= 300:
        raise OperacionInvalida("Agrega de 1 a 300 productos distintos.")
    ids = [l.oferta_id for l in pedido.lineas]
    if len(set(ids)) != len(ids):
        raise OperacionInvalida("Cada oferta se incluye en una sola línea.")
    ofertas = db.Oferta.objects.select_related("producto").filter(pk__in=ids, punto_id=pedido.punto_id, activo=True,
                                                                  producto__activo=True).order_by("id")
    if bloqueo:
        ofertas = ofertas.select_for_update(of=("self", "producto"))
    ofertas = {o.pk: o for o in ofertas}
    if set(ids) != ofertas.keys():
        raise Conflicto("Una oferta ya no está disponible en este punto.")
    punto = db.Punto.objects.get(pk=pedido.punto_id, activo=True)
    if pedido.modalidad == "mesa":
        if not punto.mesas or (completo and not pedido.mesa_id):
            raise OperacionInvalida("Selecciona una mesa disponible.")
        if pedido.mesa_id:
            mesa_disponible(pedido.punto_id, pedido.mesa_id)
    elif pedido.mesa_id:
        raise OperacionInvalida("El retiro en barra carece de mesa.")
    if pedido.naturaleza == "interno":
        trabajadores = db.Trabajador.objects.filter(pk=pedido.trabajador_id, activo=True)
        if bloqueo:
            trabajadores = trabajadores.select_for_update()
        if (completo or pedido.trabajador_id) and not list(trabajadores):
            raise OperacionInvalida("Selecciona un trabajador activo.")
    elif pedido.trabajador_id:
        raise OperacionInvalida("El trabajador solo se indica en consumo interno.")

    revisadas, registros = [], []
    for linea in pedido.lineas:
        oferta = ofertas[linea.oferta_id]
        cantidad = entero(linea.cantidad, 1, 999)
        if len(linea.observacion) > 200 or (linea.observacion and oferta.producto.tipo != "elaborado"):
            raise OperacionInvalida("La observación admite hasta 200 caracteres y solo corresponde a elaborados.")
        if linea.preparaciones:
            if oferta.producto.tipo != "elaborado" or linea.observacion or not 2 <= len(linea.preparaciones) <= cantidad:
                raise OperacionInvalida("Separa en grupos las preparaciones de un elaborado con dos o más unidades.")
            if (sum(entero(p.cantidad, 1, 999) for p in linea.preparaciones) != cantidad
                    or any(len(p.observacion) > 200 for p in linea.preparaciones)):
                raise OperacionInvalida("Las preparaciones deben sumar la cantidad pedida y cada nota admite 200 caracteres.")
        precio = oferta.precio
        if linea.autorizacion_id and linea.autorizacion_id in pedido.descartar:
            raise OperacionInvalida("La autorización seleccionada está marcada para descartar.")
        if linea.autorizacion_id and completo:
            autorizacion = db.Solicitud.objects.filter(pk=linea.autorizacion_id, pedido_id=pedido.borrador_id,
                clase="precio", estado="aprobado", oferta=oferta, producto=oferta.producto, cantidad=cantidad,
                precio_original=oferta.precio).first()
            if not autorizacion:
                raise Conflicto("Un precio especial cambió. Revisa el pedido y su autorización.")
            precio = autorizacion.precio
        revisadas.append(LineaRevisada(oferta.pk, oferta.producto.nombre, cantidad, oferta.precio,
                                      precio, precio * cantidad, linea.observacion, linea.preparaciones))
        registros.append(db.Linea(oferta=oferta, producto=oferta.producto, nombre=oferta.producto.nombre,
                                   tipo=oferta.producto.tipo, cantidad=cantidad, observacion=linea.observacion,
                                   preparaciones=[asdict(p) for p in linea.preparaciones],
                                   precio_original=oferta.precio, precio=precio))
    return revisadas, registros


def _revision(revisadas, naturaleza, pago):
    total = sum(l.subtotal_clp for l in revisadas)
    vuelto = None
    if pago:
        if naturaleza != "venta" or pago.medio not in {"efectivo", "tarjeta"}:
            raise OperacionInvalida("El medio de pago no corresponde a esta operación.")
        if pago.medio == "efectivo":
            recibido = entero(pago.efectivo_recibido_clp)
            if recibido < total:
                raise OperacionInvalida("El efectivo recibido no cubre el total.")
            vuelto = recibido - total
        elif pago.efectivo_recibido_clp is not None:
            raise OperacionInvalida("El importe recibido solo se indica para efectivo.")
    return Revision(total, vuelto, tuple(revisadas))


def _buscar_borrador(pedido, bloqueo=False):
    if not pedido.borrador_id:
        return None
    qs = db.Pedido.objects.select_for_update() if bloqueo else db.Pedido.objects
    registro = qs.filter(pk=pedido.borrador_id, punto_id=pedido.punto_id, estado="borrador").first()
    if not registro:
        raise Conflicto("El borrador ya no está disponible.")
    return registro


def _guardar_lineas(registro, lineas, descartar, *, definitivo=False):
    seleccion = {l.oferta_id: (l.cantidad, l.producto_id, l.precio_original) for l in lineas}
    for solicitud in registro.solicitudes.filter(clase="precio", estado__in=("pendiente", "aprobado")):
        vigente = (solicitud.cantidad, solicitud.producto_id, solicitud.precio_original)
        if solicitud.pk in descartar or seleccion.get(solicitud.oferta_id) != vigente or (definitivo and solicitud.estado == "pendiente"):
            solicitud.estado = "vencido"
            solicitud.save(update_fields=["estado"])
    registro.lineas.all().delete()
    for linea in lineas:
        linea.pedido = registro
    db.Linea.objects.bulk_create(lineas)


@transaction.atomic
def guardar_borrador(actor: Actor, pedido: PedidoEntrada) -> Borrador:
    """Guarda la composición sin cobrar ni ocupar una mesa."""
    exigir_permiso(actor, "preparar", pedido.punto_id)
    if pedido.fila:
        raise OperacionInvalida("El cliente ya tiene un código para retomar este pedido en caja.")
    registro = _buscar_borrador(pedido, bloqueo=True)
    _, lineas = _datos_pedido(pedido, completo=False)
    if not registro:
        registro = db.Pedido(punto_id=pedido.punto_id, creado_por_id=actor.usuario_id)
    registro.modalidad, registro.naturaleza = pedido.modalidad, pedido.naturaleza
    registro.mesa_prevista_id, registro.trabajador_id = pedido.mesa_id, pedido.trabajador_id
    registro.save()
    _guardar_lineas(registro, lineas, pedido.descartar)
    return _borrador(registro)


def revisar_pedido(actor: Actor, pedido: PedidoEntrada, pago: PagoDeclarado | None = None) -> Revision:
    """Recalcula precios, subtotal, total y vuelto desde el catálogo vigente."""
    exigir_permiso(actor, "confirmar", pedido.punto_id)
    fila.verificar(pedido)
    _buscar_borrador(pedido)
    if not cajas_del_operador(actor).filter(punto_id=pedido.punto_id, abierta=True,
                                           jornada__fecha=timezone.localdate(), jornada__abierta=True).exists():
        raise Conflicto("Abre tu caja para la jornada de hoy antes de confirmar.")
    revisadas, _ = _datos_pedido(pedido, completo=True)
    return _revision(revisadas, pedido.naturaleza, pago)


def revision_firma(revision):
    lineas = []
    for linea in sorted(revision.lineas, key=lambda l: l.oferta_id):
        datos = [linea.oferta_id, linea.cantidad, linea.precio_original_clp, linea.precio_aplicado_clp]
        if linea.preparaciones:
            datos.append([asdict(p) for p in linea.preparaciones])
        lineas.append(datos)
    return _huella(lineas)


def _resultado(pedido):
    if pedido.naturaleza == "venta":
        cobro = pedido.cobro
        vuelto = cobro.recibido - cobro.importe if cobro.recibido is not None else None
    else:
        vuelto = None
    folios = tuple(pedido.tickets.order_by("id").values_list("folio", flat=True))
    return Confirmacion(pedido.pk, pedido.total, pedido.naturaleza, folios, vuelto, pedido.confirmado)


@transaction.atomic
def confirmar_pedido(actor: Actor, caja_id: int, pedido: PedidoEntrada, pago: PagoDeclarado | None,
                     clave: str, revision_esperada: str | None = None) -> Confirmacion:
    """Confirma una operación idempotente y atómica con folios y auditoría."""
    exigir_permiso(actor, "confirmar", pedido.punto_id)
    try:
        clave = UUID(clave)
    except (TypeError, ValueError, AttributeError):
        raise OperacionInvalida("La clave de confirmación no es válida.") from None
    caja = cajas_del_operador(actor).select_for_update().get(pk=caja_id, punto_id=pedido.punto_id)
    contenido = asdict(pedido)
    if not pedido.fila:
        del contenido["fila"]
    # Conserva la huella de las confirmaciones anteriores a las preparaciones separadas.
    for linea in contenido["lineas"]:
        if not linea["preparaciones"]:
            del linea["preparaciones"]
    huella = _huella({"pedido": contenido, "pago": asdict(pago) if pago else None, "caja": caja_id,
                      "actor": actor.usuario_id, "revision": revision_esperada})
    anterior = db.Pedido.objects.filter(clave=clave).first()
    if anterior:
        if anterior.huella != huella:
            raise Conflicto("La clave ya se usó con otro contenido.")
        return _resultado(anterior)
    if not caja.abierta or not caja.jornada.abierta or caja.jornada.fecha != timezone.localdate():
        raise Conflicto("Tu caja para esta jornada debe estar abierta.")
    if (pedido.naturaleza == "venta") != (pago is not None):
        raise OperacionInvalida("Declara medio de pago para ventas y trabajador para consumo interno.")
    anticipado = fila.verificar(pedido, bloqueo=True)
    registro = _buscar_borrador(pedido, bloqueo=True)
    revisadas, lineas = _datos_pedido(pedido, completo=True, bloqueo=True)
    revision = _revision(revisadas, pedido.naturaleza, pago)
    if revision_esperada is not None and revision_firma(revision) != revision_esperada:
        raise Conflicto("El precio o las preparaciones cambiaron. Vuelve a revisar el pedido.")
    if not registro:
        registro = db.Pedido(punto_id=pedido.punto_id, creado_por_id=actor.usuario_id)
    registro.caja, registro.modalidad, registro.naturaleza = caja, pedido.modalidad, pedido.naturaleza
    registro.mesa_prevista_id, registro.trabajador_id = pedido.mesa_id, pedido.trabajador_id
    registro.total, registro.clave, registro.huella = revision.total_clp, clave, huella
    registro.estado, registro.confirmado = "confirmado", timezone.now()
    registro.save()
    _guardar_lineas(registro, lineas, pedido.descartar, definitivo=True)
    if pedido.mesa_id:
        asignar_mesa(actor, registro.pk, pedido.mesa_id)
    if pago:
        cobro = db.Cobro.objects.create(pedido=registro, medio=pago.medio, importe=registro.total,
                                        recibido=pago.efectivo_recibido_clp)
        db.Movimiento.objects.create(caja=caja, cobro=cobro, actor_id=actor.usuario_id, clase="venta",
                                     importe=registro.total)
    if anticipado:
        anticipado.venta = registro
        anticipado.save(update_fields=["venta"])
    generar_tickets(actor, registro.pk)
    registrar_evento(actor, registro.confirmado, "pedido_confirmado", "pedido", registro.pk,
                     {"punto": caja.punto_id, "monto": registro.total, "medio": pago.medio if pago else None})
    return _resultado(registro)
