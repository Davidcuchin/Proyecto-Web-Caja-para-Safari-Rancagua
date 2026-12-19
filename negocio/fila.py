"""Pedidos anticipados. El cliente solo elige ofertas, cantidades y opciones de cocina."""
import re
import secrets
from datetime import timedelta
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from . import models as db
from .errores import Conflicto, OperacionInvalida, entero
from .identidad import exigir_permiso

VIGENCIA = timedelta(minutes=90)
MAX_UNIDADES = 50
NO_DISPONIBLE = "Código incorrecto, vencido o ya cobrado. Comprueba el punto de atención."


def opciones_cocina(nombre, tipo):
    if tipo != "elaborado":
        return []
    if "hamburguesa" in nombre.casefold():
        return ["Sin tomate", "Sin lechuga", "Sin cebolla", "Sin pepinillos", "Sin queso", "Sin tocino",
                "Sin mayonesa", "Sin kétchup", "Sin mostaza", "Sin salsa de la casa", "Salsas aparte"]
    if "papas fritas" in nombre.casefold():
        return ["Sin sal", "Sin mayonesa", "Sin kétchup", "Sin mostaza", "Salsas aparte"]
    return ["Sin sal añadida", "Sin condimentos", "Sin salsas", "Salsas aparte"]


def catalogo(punto_id):
    return db.Oferta.objects.select_related("producto").filter(
        punto_id=punto_id, punto__activo=True, activo=True, producto__activo=True).order_by("pk")


def _seleccion(punto_id, grupos):
    if not isinstance(grupos, list) or not 1 <= len(grupos) <= MAX_UNIDADES:
        raise OperacionInvalida("Revisa las cantidades de tu pedido.")
    cantidades = {}
    total = 0
    for grupo in grupos:
        if not isinstance(grupo, dict) or set(grupo) != {"oferta", "cantidad", "opciones"}:
            raise OperacionInvalida("Revisa los productos de tu pedido.")
        oferta = entero(grupo["oferta"], 1, 999999999999999)
        cantidad = entero(grupo["cantidad"], 1, MAX_UNIDADES)
        total += cantidad
        if total > MAX_UNIDADES:
            raise OperacionInvalida(f"El pedido admite hasta {MAX_UNIDADES} unidades.")
        notas = grupo["opciones"]
        if not isinstance(notas, list) or len(notas) > 20 or any(not isinstance(n, str) for n in notas):
            raise OperacionInvalida("Revisa las opciones de cocina.")
        preparaciones = cantidades.setdefault(oferta, {})
        clave = frozenset(notas)
        preparaciones[clave] = preparaciones.get(clave, 0) + cantidad

    ofertas = catalogo(punto_id).in_bulk(cantidades)
    if ofertas.keys() != cantidades.keys():
        raise Conflicto("Un producto dejó de estar disponible. Actualiza el menú y revisa tu pedido.")
    lineas = []
    for pk, variantes in cantidades.items():
        oferta = ofertas[pk]
        producto = oferta.producto
        permitidas = opciones_cocina(producto.nombre, producto.tipo)
        preparaciones = []
        for notas, cantidad in variantes.items():
            if notas.difference(permitidas):
                raise OperacionInvalida("Elige las opciones disponibles para cada producto.")
            preparaciones.append({"cantidad": cantidad, "observacion": ", ".join(n for n in permitidas if n in notas)})
        lineas.append({"oferta": str(pk), "producto": producto.pk, "nombre": producto.nombre,
                       "tipo": producto.tipo, "precio": oferta.precio, "cantidad": sum(variantes.values()),
                       "nota": preparaciones[0]["observacion"] if len(preparaciones) == 1 else "",
                       "preparaciones": preparaciones if len(preparaciones) > 1 else []})
    return lineas


def crear(punto_id, datos, origen):
    """Repetir el mismo envío devuelve el código original incluso si se perdió la respuesta."""
    try:
        solicitud = UUID(datos.get("solicitud"))
    except (AttributeError, ValueError, TypeError):
        raise OperacionInvalida("Vuelve a abrir el menú para generar el código.") from None
    ahora = timezone.now()
    huella = salted_hmac("safari.fila", origen, algorithm="sha256").hexdigest()
    registros = db.PedidoFila.objects
    if registros.filter(origen=huella, vence__gt=ahora + VIGENCIA - timedelta(minutes=1)).count() >= 60:
        raise OperacionInvalida("Hay muchos pedidos desde esta red. Espera un minuto e inténtalo nuevamente.")
    lineas = _seleccion(punto_id, datos.get("grupos"))
    # Mantener los códigos fuera de circulación un día más para evitar confundir capturas antiguas.
    registros.filter(vence__lt=ahora - timedelta(days=1)).delete()
    for _ in range(6):
        try:
            with transaction.atomic():
                fila, _ = registros.get_or_create(solicitud=solicitud, defaults={
                    "punto_id": punto_id, "codigo": f"{secrets.randbelow(1000000):06d}",
                    "lineas": lineas, "vence": ahora + VIGENCIA, "origen": huella,
                })
        except IntegrityError:
            continue  # Dos solicitudes eligieron el mismo código.
        if fila.punto_id != punto_id or fila.lineas != lineas or fila.venta_id or fila.vence <= ahora:
            raise Conflicto("Esta selección cambió o ya finalizó. Revisa el menú antes de continuar.")
        return fila
    raise Conflicto("No pudimos asignar un código. Vuelve a intentarlo.")


def cargar(actor, punto_id, codigo):
    exigir_permiso(actor, "confirmar", punto_id)
    if not re.fullmatch(r"[0-9]{6}", codigo):
        raise OperacionInvalida("Ingresa los seis dígitos del código.")
    fila = db.PedidoFila.objects.filter(punto_id=punto_id, codigo=codigo, venta=None, vence__gt=timezone.now()).first()
    if not fila:
        raise Conflicto(NO_DISPONIBLE)
    ofertas = catalogo(punto_id).in_bulk(int(l["oferta"]) for l in fila.lineas)
    cambios, lineas = [], []
    for linea in fila.lineas:
        oferta = ofertas.get(int(linea["oferta"]))
        if (not oferta or oferta.producto_id != linea["producto"] or oferta.producto.tipo != linea["tipo"]
                or oferta.producto.nombre != linea["nombre"]):
            raise Conflicto(f'{linea["nombre"]} cambió o ya no está disponible. Revisa el pedido con el cliente.')
        if oferta.precio != linea["precio"]:
            cambios.append({"nombre": linea["nombre"], "antes": linea["precio"], "ahora": oferta.precio})
        lineas.append({k: linea[k] for k in ("oferta", "cantidad", "nota", "preparaciones")})
    return {"fila": str(fila.solicitud), "lineas": lineas, "cambios": cambios}


def verificar(pedido, bloqueo=False):
    if not pedido.fila:
        return None
    if pedido.naturaleza != "venta" or pedido.borrador_id:
        raise OperacionInvalida("El código de fila corresponde a una venta directa.")
    filas = db.PedidoFila.objects
    if bloqueo:
        filas = filas.select_for_update()
    fila = filas.filter(solicitud=pedido.fila, punto_id=pedido.punto_id, venta=None).first()
    if not fila or fila.vence <= timezone.now():
        raise Conflicto(NO_DISPONIBLE)
    return fila
