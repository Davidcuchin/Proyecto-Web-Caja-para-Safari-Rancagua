"""Apertura, cierre y conciliación de cajas."""
from datetime import date

from django.conf import settings
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from . import models as db
from .auditoria import registrar_evento
from .contratos import Actor, CajaResumen, Jornada
from .errores import Conflicto, entero, texto
from .identidad import exigir_permiso


def resumen_jornada(jornada):
    return Jornada(jornada.pk, jornada.fecha, jornada.abierta, db.Caja.objects.filter(jornada=jornada, abierta=True).count())


@transaction.atomic
def abrir_jornada(actor: Actor, fecha_operativa: date) -> Jornada:
    """Abre la fecha operativa local y devuelve la jornada compartida vigente."""
    exigir_permiso(actor, "caja")
    if fecha_operativa != timezone.localdate():
        raise Conflicto("La jornada se abre para la fecha local actual.")
    # El modo normal conserva una fecha única. En la demo se crean jornadas
    # independientes sin reabrir ni alterar registros que ya fueron conciliados.
    vigente = db.Jornada.objects.select_for_update().filter(abierta=True).first()
    if vigente:
        if vigente.fecha != fecha_operativa:
            raise Conflicto("Cierra la jornada anterior antes de abrir otra.")
        return resumen_jornada(vigente)
    if settings.TERMINAL_DEMO:
        jornada, creada = db.Jornada.objects.select_for_update().get_or_create(
            abierta=True, defaults={"fecha": fecha_operativa, "abierta_por_id": actor.usuario_id,
                                   "repeticion_demo": True})
        if jornada.fecha != fecha_operativa:
            raise Conflicto("Cierra la jornada anterior antes de abrir otra.")
    else:
        jornada, creada = db.Jornada.objects.select_for_update().get_or_create(
            fecha=fecha_operativa, repeticion_demo=False, defaults={"abierta_por_id": actor.usuario_id})
        if not jornada.abierta:
            raise Conflicto("La jornada de hoy ya se cerró.")
    if creada:
        registrar_evento(actor, timezone.now(), "jornada_abierta", "jornada", jornada.pk, {})
    return resumen_jornada(jornada)


def resumen_caja(caja):
    movimiento = caja.movimientos.aggregate(
        venta_efectivo=Sum("importe", filter=Q(clase="venta", cobro__medio="efectivo"), default=0),
        reverso_efectivo=Sum("importe", filter=Q(clase="reverso", cobro__medio="efectivo"), default=0),
        venta_tarjeta=Sum("importe", filter=Q(clase="venta", cobro__medio="tarjeta"), default=0),
        reverso_tarjeta=Sum("importe", filter=Q(clase="reverso", cobro__medio="tarjeta"), default=0),
    )
    efectivo = movimiento["venta_efectivo"] - movimiento["reverso_efectivo"]
    tarjeta = movimiento["venta_tarjeta"] - movimiento["reverso_tarjeta"]
    interno = db.Pedido.objects.filter(caja=caja, naturaleza="interno", estado="confirmado").aggregate(
        importe=Sum("total", default=0))["importe"]
    return CajaResumen(caja.pk, caja.jornada_id, caja.punto_id, caja.fondo, efectivo, tarjeta, interno,
                       caja.fondo + efectivo, caja.abierta, caja.diferencia)


def cajas_del_operador(actor):
    if settings.TERMINAL_DEMO:
        return db.Caja.objects.filter(punto_id__in=actor.puntos_ids)
    return db.Caja.objects.filter(cajero_id=actor.usuario_id)


def obtener_caja(actor: Actor, punto_id: int, jornada_id: int) -> CajaResumen | None:
    """Consulta los totales de la caja del punto en la jornada indicada."""
    exigir_permiso(actor, "caja", punto_id)
    caja = cajas_del_operador(actor).filter(punto_id=punto_id, jornada_id=jornada_id).order_by("-abierta", "-id").first()
    return resumen_caja(caja) if caja else None


@transaction.atomic
def abrir_caja(actor: Actor, punto_id: int, jornada_id: int, fondo_clp: int) -> CajaResumen:
    """Abre una caja propia y guarda el fondo declarado y verificado."""
    exigir_permiso(actor, "caja", punto_id)
    fondo = entero(fondo_clp, maximo=999999999)
    jornada = db.Jornada.objects.select_for_update().get(pk=jornada_id)
    db.Punto.objects.select_for_update().get(pk=punto_id, activo=True)
    if not jornada.abierta or jornada.fecha != timezone.localdate():
        raise Conflicto("Abre la jornada de hoy primero.")
    if db.Caja.objects.filter(cajero_id=actor.usuario_id, abierta=True).exists():
        raise Conflicto("Ya tienes una caja abierta.")
    if cajas_del_operador(actor).filter(jornada=jornada, punto_id=punto_id).exists():
        if settings.TERMINAL_DEMO:
            raise Conflicto("La caja de este punto ya fue abierta para esta jornada.")
        raise Conflicto("Tu caja de este punto ya se cerró para esta jornada.")
    caja = db.Caja.objects.create(jornada=jornada, punto_id=punto_id, cajero_id=actor.usuario_id, fondo=fondo)
    registrar_evento(actor, timezone.now(), "caja_abierta", "caja", caja.pk, {"punto": punto_id, "monto": fondo})
    return resumen_caja(caja)


@transaction.atomic
def cerrar_caja(actor: Actor, caja_id: int, contado_clp: int, motivo: str = "") -> CajaResumen:
    """Liquida la caja propia, serializada con confirmaciones y reversos."""
    exigir_permiso(actor, "caja")
    contado = entero(contado_clp)
    caja = cajas_del_operador(actor).select_for_update().get(pk=caja_id)
    exigir_permiso(actor, "caja", caja.punto_id)
    if not caja.abierta:
        raise Conflicto("Esta caja ya se cerró.")
    diferencia = contado - resumen_caja(caja).efectivo_esperado_clp
    caja.motivo = texto(motivo) if diferencia or motivo.strip() else ""
    caja.abierta, caja.contado, caja.diferencia, caja.cerrada_en = False, contado, diferencia, timezone.now()
    caja.save(update_fields=["abierta", "contado", "diferencia", "motivo", "cerrada_en"])
    registrar_evento(actor, caja.cerrada_en, "caja_cerrada", "caja", caja.pk, {"diferencia": diferencia})
    return resumen_caja(caja)


@transaction.atomic
def cerrar_jornada(actor: Actor, jornada_id: int) -> Jornada:
    """Cierra por cajero con la totalidad de cajas ya cerradas."""
    exigir_permiso(actor, "caja")
    jornada = db.Jornada.objects.select_for_update().get(pk=jornada_id)
    if not jornada.abierta or db.Caja.objects.filter(jornada=jornada, abierta=True).exists():
        raise Conflicto("Cierra todas las cajas antes de finalizar la jornada.")
    jornada.abierta, jornada.cerrada_por_id, jornada.cerrada_en = False, actor.usuario_id, timezone.now()
    jornada.save(update_fields=["abierta", "cerrada_por", "cerrada_en"])
    registrar_evento(actor, jornada.cerrada_en, "jornada_cerrada", "jornada", jornada.pk, {})
    return resumen_jornada(jornada)
