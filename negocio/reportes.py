"""Consultas agregadas de operaciones y entregas."""
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db.models import Avg, BigIntegerField, Count, F, Q, Sum
from django.utils import timezone

from . import models as db
from .contratos import Actor, ProductoConsumido, ResumenPeriodo
from .errores import OperacionInvalida
from .identidad import exigir_permiso


def resumir_periodo(actor: Actor, inicio: date, fin: date, punto_id: int | None = None) -> ResumenPeriodo:
    """Agrega ventas, consumos y tiempos confirmados en fechas inclusivas de Chile."""
    exigir_permiso(actor, "administrar")
    if inicio > fin or (fin - inicio).days > 3660 or fin.year >= 9999:
        raise OperacionInvalida("Selecciona un período válido de hasta 10 años.")
    desde = timezone.make_aware(datetime.combine(inicio, time.min))
    hasta = timezone.make_aware(datetime.combine(fin + timedelta(days=1), time.min))
    pedidos = db.Pedido.objects.filter(confirmado__gte=desde, confirmado__lt=hasta)
    if punto_id is not None:
        db.Punto.objects.get(pk=punto_id)
        pedidos = pedidos.filter(punto_id=punto_id)
    vigentes = pedidos.filter(estado="confirmado")
    ventas = vigentes.filter(naturaleza="venta")
    internos = vigentes.filter(naturaleza="interno")
    cifras = vigentes.aggregate(
        ventas_clp=Sum("total", filter=Q(naturaleza="venta"), default=0),
        cantidad_ventas=Count("id", filter=Q(naturaleza="venta")),
        consumo_clp=Sum("total", filter=Q(naturaleza="interno"), default=0),
        cantidad_consumos=Count("id", filter=Q(naturaleza="interno")),
        completos=Count("id", filter=Q(entrega_completa__isnull=False)),
        pendientes=Count("id", filter=Q(entrega_completa__isnull=True)),
        promedio=Avg(F("entrega_completa") - F("confirmado")),
    )
    ranking = (db.Linea.objects.filter(pedido__in=ventas).values("producto_id")
               .annotate(unidades=Sum("cantidad")).order_by("-unidades", "producto_id")[:25])
    consumos = internos.values("trabajador_id").annotate(importe=Sum("total")).order_by("-importe", "trabajador_id")
    productos_por_trabajador = defaultdict(list)
    detalle = (db.Linea.objects.filter(pedido__in=internos).values("pedido__trabajador_id", "producto_id", "nombre")
               .annotate(unidades=Sum("cantidad"), importe=Sum(F("cantidad") * F("precio"), output_field=BigIntegerField()))
               .order_by("pedido__trabajador_id", "nombre", "producto_id"))
    for producto in detalle:
        productos_por_trabajador[producto["pedido__trabajador_id"]].append(
            ProductoConsumido(producto["producto_id"], producto["nombre"], producto["unidades"], producto["importe"])
        )
    return ResumenPeriodo(cifras["ventas_clp"], cifras["cantidad_ventas"], cifras["consumo_clp"], cifras["cantidad_consumos"],
        pedidos.filter(naturaleza="venta", estado="anulado").count(),
        cifras["promedio"].total_seconds() if cifras["promedio"] is not None else None,
        cifras["completos"], cifras["pendientes"],
        tuple((p["producto_id"], p["unidades"]) for p in ranking),
        tuple((t["trabajador_id"], t["importe"]) for t in consumos),
        {pk: tuple(productos) for pk, productos in productos_por_trabajador.items()})
