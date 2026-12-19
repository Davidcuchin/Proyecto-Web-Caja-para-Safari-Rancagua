"""Contratos HTTP autenticados para las pantallas del POS."""
import json
import time
from datetime import date
from dataclasses import asdict

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, RequestDataTooBig, ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from negocio import administracion, atencion, autorizaciones, cajas, fila, mesas, models as db, pedidos, reportes, tickets
from negocio.contratos import LineaEntrada, PagoDeclarado, PedidoEntrada, Preparacion
from negocio.errores import Conflicto, OperacionInvalida, entero, texto
from negocio.identidad import actor_de, iniciar_sesion

from .proyecciones import estado_ui
from .seguimiento import datos_comprobante
from .session import REAUTENTICACION
from .views import origen, terminal_bloqueada


def _error(mensaje, estado, codigo=""):
    return JsonResponse({"error": mensaje, "codigo": codigo}, status=estado)


def _objeto(valor):
    if not isinstance(valor, dict):
        raise OperacionInvalida("Se esperaba un objeto JSON.")
    return valor


def _lista(valor):
    if not isinstance(valor, list):
        raise OperacionInvalida("Se esperaba una lista.")
    return valor


def _id(valor, opcional=False):
    if opcional and valor in (None, ""):
        return None
    if isinstance(valor, str) and 0 < len(valor) <= 15 and valor.isascii() and valor.isdigit():
        valor = int(valor)
    return entero(valor, 1, 999999999999999)


def _str(valor, maximo=200):
    if not isinstance(valor, str) or len(valor) > maximo:
        raise OperacionInvalida("Revisa la longitud y el formato de los campos.")
    return valor


def _booleano(valor):
    if type(valor) is not bool:
        raise OperacionInvalida("La decisión debe ser afirmativa o negativa.")
    return valor


def _linea(data):
    linea = _objeto(data)
    cantidad = entero(linea.get("cantidad"), 1, 999)
    grupos = _lista(linea.get("preparaciones", []))
    if len(grupos) > cantidad:
        raise OperacionInvalida("Hay más preparaciones que unidades pedidas.")
    preparaciones = tuple(Preparacion(entero(p.get("cantidad"), 1, 999), _str(p.get("observacion", "")))
                          for p in map(_objeto, grupos))
    return LineaEntrada(_id(linea.get("oferta")), cantidad, _str(linea.get("nota", "")),
                        _id(linea.get("autorizacion"), True), preparaciones)


def _pedido(data):
    data = _objeto(data)
    lineas = _lista(data.get("lineas"))
    if len(lineas) > 300:
        raise OperacionInvalida("El pedido admite hasta 300 líneas.")
    descartar = _lista(data.get("descartar", []))
    if len(descartar) > 300:
        raise OperacionInvalida("Hay demasiadas autorizaciones para revisar.")
    return PedidoEntrada(_id(data.get("punto")), _str(data.get("modalidad"), 8), _str(data.get("operacion"), 8),
        tuple(map(_linea, lineas)),
        _id(data.get("mesa"), True), _id(data.get("trabajador"), True), _id(data.get("id"), True), tuple(sorted({_id(s) for s in descartar})),
        _str(data.get("fila", ""), 36))


def _pago(data):
    if data is None:
        return None
    pago = _objeto(data)
    return PagoDeclarado(_str(pago.get("medio"), 8), pago.get("recibido"))


def _entrada(request):
    if request.content_type != "application/json":
        raise OperacionInvalida("La solicitud debe utilizar JSON.")
    return _objeto(json.loads(request.body))


def _validar_http(exc):
    if isinstance(exc, PermissionDenied):
        return _error(str(exc) or "Operación fuera de tu alcance.", 403)
    if isinstance(exc, ObjectDoesNotExist):
        return _error("El registro no está disponible.", 404)
    if isinstance(exc, (Conflicto, IntegrityError)):
        return _error(str(exc.messages[0]) if isinstance(exc, Conflicto)
                      else "El registro cambió o ya existe. Actualiza e inténtalo nuevamente.", 409)
    if isinstance(exc, ValidationError):
        return _error(" ".join(exc.messages), 400)
    return _error("Revisa el formato de los campos.", 400)


PROBLEMAS = (ValidationError, ValueError, UnicodeError, RecursionError, ObjectDoesNotExist,
             PermissionDenied, IntegrityError, RequestDataTooBig)


@never_cache
@require_GET
def estado(request):
    if terminal_bloqueada(request):
        return _error("Pasa una tarjeta para activar la terminal.", 423)
    if not request.user.is_authenticated:
        return _error("Inicia sesión para continuar.", 401)
    try:
        return JsonResponse(estado_ui(request.user, actor_de(request.user), request.GET.get("vista", ""),
                                      _id(request.GET.get("punto"), True)))
    except PROBLEMAS as exc:
        return _validar_http(exc)


def _confirmar(actor, data):
    registro = pedidos.confirmar_pedido(actor, _id(data.get("caja")), _pedido(data.get("pedido")),
        _pago(data.get("pago")), _str(data.get("clave"), 36), texto(data.get("revision"), 64))
    respuesta = asdict(registro)
    if registro.naturaleza == "venta":
        ticket = db.Ticket.objects.select_related("pedido__punto", "pedido__mesa_prevista", "pedido__cobro").get(
            pedido_id=registro.pedido_id, destino="comprobante")
        respuesta["comprobante"] = datos_comprobante(ticket)
    return respuesta


def _revisar(actor, data):
    revision = pedidos.revisar_pedido(actor, _pedido(data.get("pedido")))
    return {**asdict(revision), "firma": pedidos.revision_firma(revision)}


@transaction.atomic
def _precio(actor, data):
    borrador = pedidos.guardar_borrador(actor, _pedido(data.get("pedido")))
    resultado = autorizaciones.solicitar_precio(actor, borrador.id, _id(data.get("oferta")),
                  entero(data.get("cantidad"), 1, 999), entero(data.get("precio"), 0, 999999999), _str(data.get("motivo")))
    return {"borrador": str(borrador.id), "solicitud": resultado.id}


def _recurso(data):
    recurso = _str(data.get("recurso"), 12)
    if recurso not in administracion.RECURSOS:
        raise OperacionInvalida("Selecciona un recurso válido.")
    return recurso


def _guardar(actor, data):
    campos = _objeto(data.get("campos")).copy()
    for relacion in {"punto", "producto"} & campos.keys():
        campos[relacion] = _id(campos[relacion])
    if "puntos" in campos:
        campos["puntos"] = tuple(_id(p) for p in _lista(campos["puntos"]))
    if "mesas" in campos:
        _booleano(campos["mesas"])
    return asdict(administracion.guardar_registro(actor, _recurso(data), campos, _id(data.get("id"), True)))


def _reportar(actor, data):
    inicio = date.fromisoformat(_str(data.get("inicio"), 10))
    fin = date.fromisoformat(_str(data.get("fin"), 10))
    informe = reportes.resumir_periodo(actor, inicio, fin, _id(data.get("punto"), True))
    nombres = {p.pk: p.nombre for p in db.Producto.objects.filter(pk__in=[pk for pk, _ in informe.unidades_por_producto])}
    trabajadores = {p.pk: p.nombre for p in db.Trabajador.objects.filter(pk__in=[pk for pk, _ in informe.consumo_clp_por_trabajador])}
    resultado = asdict(informe)
    detalle = resultado.pop("productos_por_trabajador")
    return {**resultado, "productos": [{"nombre": nombres[pk], "cantidad": n} for pk, n in informe.unidades_por_producto],
            "trabajadores": [{"nombre": trabajadores[pk], "cantidad": n, "productos": detalle.get(pk, ())}
                             for pk, n in informe.consumo_clp_por_trabajador]}


def _reauth(request, data):
    cuenta = request.user.username
    sesion = iniciar_sesion(cuenta, _str(data.get("contrasena"), 4096), origen(request), _str(data.get("codigo", ""), 6))
    if sesion.usuario_id != request.user.pk:
        raise PermissionDenied
    request.session["confirmada"] = int(time.time())
    return {}


def _perfil(actor, data):
    from negocio.identidad import actualizar_nombre
    return asdict(actualizar_nombre(actor, _str(data.get("nombre"), 90)))


ACCIONES = {
    "cargar-fila": lambda a, d: fila.cargar(a, _id(d.get("punto")), _str(d.get("codigo"), 6)),
    "revisar": _revisar,
    "confirmar": _confirmar,
    "borrador": lambda a, d: asdict(pedidos.guardar_borrador(a, _pedido(d.get("pedido")))),
    "precio": _precio,
    "solicitar-anulacion": lambda a, d: asdict(autorizaciones.solicitar_anulacion(a, _id(d.get("pedido")), _str(d.get("motivo")))),
    "resolver": lambda a, d: asdict(autorizaciones.resolver_solicitud(a, _id(d.get("id")), _booleano(d.get("aprobar")), _str(d.get("motivo")))),
    "abrir-jornada": lambda a, d: asdict(cajas.abrir_jornada(a, timezone.localdate())),
    "cerrar-jornada": lambda a, d: asdict(cajas.cerrar_jornada(a, _id(d.get("jornada")))),
    "abrir-caja": lambda a, d: asdict(cajas.abrir_caja(a, _id(d.get("punto")), _id(d.get("jornada")), d.get("fondo"))),
    "cerrar-caja": lambda a, d: asdict(cajas.cerrar_caja(a, _id(d.get("caja")), d.get("contado"), _str(d.get("motivo", "")))),
    "trasladar": lambda a, d: asdict(mesas.trasladar_mesa(a, _id(d.get("pedido")), _id(d.get("mesa")))),
    "liberar": lambda a, d: asdict(mesas.liberar_mesa(a, _id(d.get("pedido")))),
    "preparar": lambda a, d: asdict(atencion.marcar_preparado(a, _str(d.get("folio"), 50))),
    "entregar": lambda a, d: asdict(atencion.registrar_entrega(a, _id(d.get("linea")), entero(d.get("cantidad"), 1, 999))),
    "comprobante": lambda a, d: asdict(tickets.copiar_comprobante(a, _str(d.get("folio"), 50))),
    "guardar-registro": _guardar,
    "anular-registro": lambda a, d: asdict(administracion.anular_registro(a, _recurso(d), _id(d.get("id")), _str(d.get("motivo")))),
    "reactivar-mesa": lambda a, d: asdict(administracion.reactivar_mesa(a, _id(d.get("id")))),
    "reportar": _reportar,
    "perfil": _perfil,
}


@never_cache
@require_POST
def operacion(request, nombre):
    if terminal_bloqueada(request):
        return _error("Pasa una tarjeta para activar la terminal.", 423)
    if not request.user.is_authenticated:
        return _error("Inicia sesión para continuar.", 401)
    try:
        data = _entrada(request)
        if nombre == "reauth":
            return JsonResponse(_reauth(request, data))
        actor = actor_de(request.user)
        accion = ACCIONES.get(nombre)
        if not accion:
            return _error("Operación no disponible.", 404)
        sensible = (nombre in {"resolver", "anular-registro", "reactivar-mesa"}
                    or nombre == "guardar-registro" and data.get("recurso") == "usuario")
        if sensible and actor.rol != "admin":
            raise PermissionDenied("Tu perfil no tiene permiso para esta operación.")
        if sensible and int(time.time()) - request.session.get("confirmada", 0) >= REAUTENTICACION:
            return _error("Confirma tu identidad para continuar.", 403, "reauth")
        return JsonResponse(accion(actor, data))
    except PROBLEMAS as exc:
        return _validar_http(exc)
