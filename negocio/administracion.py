"""Mantención de catálogos con campos explícitos y bajas lógicas."""
import re

from django.db import transaction
from django.utils import timezone

from . import models as db
from .auditoria import registrar_evento
from .contratos import Actor, Recurso, Registro, ValorCampo
from .errores import Conflicto, OperacionInvalida, entero, texto
from .identidad import exigir_permiso, revocar_sesiones

RECURSOS = {"producto": db.Producto, "punto": db.Punto, "oferta": db.Oferta, "mesa": db.Mesa,
            "usuario": db.Usuario, "trabajador": db.Trabajador}


def registro_de(recurso, objeto):
    activo = objeto.is_active if recurso == "usuario" else objeto.activo
    if recurso == "usuario":
        datos = {"nombre": objeto.nombre, "cuenta": objeto.username, "rol": objeto.rol,
                 "puntos": tuple(p.pk for p in objeto.puntos.all())}
    elif recurso == "producto":
        datos = {"nombre": objeto.nombre, "tipo": objeto.tipo, "imagen": objeto.imagen}
    elif recurso == "punto":
        datos = {"nombre": objeto.nombre, "mesas": objeto.mesas}
    elif recurso == "oferta":
        datos = {"punto": objeto.punto_id, "producto": objeto.producto_id, "precio": objeto.precio}
    elif recurso == "mesa":
        datos = {"punto": objeto.punto_id, "codigo": objeto.codigo}
    else:
        datos = {"nombre": objeto.nombre, "codigo": objeto.codigo}
    return Registro(objeto.pk, recurso, activo, datos)


def listar_registros(actor: Actor, recurso: Recurso, incluir_anulados: bool = True) -> tuple[Registro, ...]:
    """Devuelve las proyecciones administrativas sin campos de autenticación."""
    exigir_permiso(actor, "administrar")
    filas = RECURSOS[recurso].objects.order_by("id")
    if not incluir_anulados:
        filas = filas.filter(**{"is_active" if recurso == "usuario" else "activo": True})
    if recurso == "usuario":
        filas = filas.prefetch_related("puntos")
    return tuple(registro_de(recurso, fila) for fila in filas)


def _usuario(actor, objeto, campos):
    cuenta = texto(campos.get("cuenta"), 90).lower()
    if not re.fullmatch(r"[a-z0-9._-]+", cuenta):
        raise OperacionInvalida("Usa letras, números, puntos, guiones o guiones bajos en Usuario.")
    rol = campos.get("rol")
    if not isinstance(rol, str) or rol not in dict(db.ROL):
        raise OperacionInvalida("Selecciona un perfil válido.")
    ids = set(campos.get("puntos", ()))
    if rol == "admin":
        ids.clear()
    if rol != "admin" and not ids:
        raise OperacionInvalida("Asigna al menos un punto de atención.")
    puntos = list(db.Punto.objects.select_for_update(of=("self",)).filter(pk__in=ids, activo=True).order_by("id"))
    if len(puntos) != len(ids):
        raise OperacionInvalida("Selecciona puntos activos.")
    if objeto.pk == actor.usuario_id and objeto.rol != rol:
        raise Conflicto("Tu cuenta administrativa no admite cambios de rol propios.")
    if objeto.pk:
        cajas = db.Caja.objects.filter(cajero_id=objeto.pk, abierta=True)
        if cajas.exists() and (rol != "cajero" or cajas.exclude(punto_id__in=ids).exists()):
            raise Conflicto("El cajero debe cerrar sus cajas antes de cambiar su acceso.")
    cerrar = bool(objeto.pk and (objeto.rol != rol or objeto.username != cuenta
                                or set(objeto.puntos.values_list("id", flat=True)) != ids))
    if not objeto.pk:
        objeto.set_unusable_password()
    objeto.nombre, objeto.username, objeto.rol = texto(campos.get("nombre"), 90), cuenta, rol
    objeto.full_clean()
    objeto.save()
    objeto.puntos.set(puntos)
    if cerrar:
        revocar_sesiones(objeto.pk)


@transaction.atomic
def guardar_registro(actor: Actor, recurso: Recurso, campos: dict[str, ValorCampo], registro_id: int | None = None) -> Registro:
    """Crea o modifica campos aprobados de un recurso administrativo."""
    exigir_permiso(actor, "administrar")
    modelo = RECURSOS[recurso]
    objeto = modelo.objects.select_for_update().get(pk=registro_id) if registro_id else modelo()
    if registro_id and not (objeto.is_active if recurso == "usuario" else objeto.activo):
        raise Conflicto("El registro se encuentra anulado.")
    if recurso == "usuario":
        _usuario(actor, objeto, campos)
    else:
        if recurso in {"producto", "punto", "trabajador"}:
            objeto.nombre = texto(campos.get("nombre"), 90)
        if recurso == "producto":
            objeto.tipo = campos.get("tipo")
            if not isinstance(objeto.tipo, str) or objeto.tipo not in dict(db.TIPO):
                raise OperacionInvalida("Selecciona un tipo de producto válido.")
        if recurso == "punto":
            objeto.mesas = campos.get("mesas") is True
            if not objeto.mesas and objeto.pk and db.Mesa.objects.filter(punto=objeto, activo=True).exists():
                raise Conflicto("Anula las mesas activas antes de quitar el servicio en mesa.")
        if recurso in {"oferta", "mesa"}:
            objeto.punto_id = entero(campos.get("punto"), 1)
            punto = db.Punto.objects.get(pk=objeto.punto_id, activo=True)
            if recurso == "mesa":
                # Bloquea la relación con el punto al habilitar mesas nuevas.
                punto = db.Punto.objects.select_for_update().get(pk=punto.pk, activo=True)
                if not punto.mesas:
                    raise Conflicto("Este punto no admite mesas.")
        if recurso == "oferta":
            producto = db.Producto.objects.get(pk=entero(campos.get("producto"), 1), activo=True)
            if registro_id and (objeto.producto_id != producto.pk or
                                db.Oferta.objects.filter(pk=registro_id).exclude(punto_id=objeto.punto_id).exists()):
                if db.Linea.objects.filter(oferta_id=registro_id).exists():
                    raise Conflicto("Una oferta con historial conserva su producto y punto.")
            objeto.producto_id = producto.pk
            objeto.precio = entero(campos.get("precio"), 1, 999999999)
        if recurso in {"mesa", "trabajador"}:
            objeto.codigo = texto(campos.get("codigo"), 2 if recurso == "mesa" else 90).upper()
        if recurso == "mesa" and registro_id and db.Ocupacion.objects.filter(mesa_id=registro_id).exists():
            if db.Mesa.objects.filter(pk=registro_id).exclude(punto_id=objeto.punto_id, codigo=objeto.codigo).exists():
                raise Conflicto("Una mesa con historial conserva su código y punto.")
        objeto.full_clean()
        objeto.save()
    registrar_evento(actor, timezone.now(), "registro_editado" if registro_id else "registro_creado",
                     recurso, objeto.pk, {"rol": objeto.rol} if recurso == "usuario" else {})
    return registro_de(recurso, objeto)


@transaction.atomic
def anular_registro(actor: Actor, recurso: Recurso, registro_id: int, motivo: str) -> Registro:
    """Anula un registro manteniendo referencias operativas e históricas."""
    exigir_permiso(actor, "administrar")
    motivo = texto(motivo)
    objeto = RECURSOS[recurso].objects.select_for_update().get(pk=registro_id)
    if recurso == "usuario":
        if registro_id == actor.usuario_id or db.Caja.objects.filter(cajero_id=registro_id, abierta=True).exists():
            raise Conflicto("No puedes anular tu cuenta o la de un cajero con caja abierta.")
        objeto.is_active = False
        objeto.save(update_fields=["is_active"])
        revocar_sesiones(objeto.pk)
    else:
        if recurso == "mesa" and db.Ocupacion.objects.filter(mesa_id=registro_id, hasta__isnull=True).exists():
            raise Conflicto("Libera la mesa antes de anularla.")
        if recurso == "punto" and (db.Caja.objects.filter(punto_id=registro_id, abierta=True).exists()
                or db.Ocupacion.objects.filter(mesa__punto_id=registro_id, hasta__isnull=True).exists()
                or db.Linea.objects.filter(pedido__punto_id=registro_id, pedido__estado="confirmado",
                                            pedido__entrega_completa__isnull=True).exists()):
            raise Conflicto("Cierra las cajas y completa la atención antes de anular este punto.")
        objeto.activo = False
        objeto.save(update_fields=["activo"])
    registrar_evento(actor, timezone.now(), "registro_anulado", recurso, objeto.pk, {"motivo": motivo})
    return registro_de(recurso, objeto)


@transaction.atomic
def reactivar_mesa(actor: Actor, mesa_id: int) -> Registro:
    """Vuelve a habilitar la mesa existente y conserva su historial."""
    exigir_permiso(actor, "administrar")
    mesa = db.Mesa.objects.select_for_update().get(pk=mesa_id)
    punto = db.Punto.objects.select_for_update().get(pk=mesa.punto_id)
    if not punto.activo or not punto.mesas:
        raise Conflicto("El punto debe estar activo y admitir mesas para reactivarla.")
    if not mesa.activo:
        mesa.activo = True
        mesa.save(update_fields=["activo"])
        registrar_evento(actor, timezone.now(), "mesa_reactivada", "mesa", mesa.pk, {"punto": punto.pk})
    return registro_de("mesa", mesa)
