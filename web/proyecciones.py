"""Traduce datos del negocio al formato de las pantallas existentes."""
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from negocio import administracion, atencion, cajas, catalogo, mesas, models as db, pedidos, tickets
from negocio.fila import opciones_cocina
from negocio.identidad import exigir_permiso

VISTAS = {
    "venta": "preparar", "mesas": "mesas", "caja": "caja", "cocina": "cocina",
    "entregas": "barra", "administracion": "administrar", "autorizaciones": "administrar",
    "reportes": "administrar", "perfil": "contexto",
}


def usuario_ui(usuario, actor):
    return {"id": str(usuario.pk), "nombre": usuario.nombre or usuario.username, "cuenta": usuario.username,
            "rol": usuario.rol, "activo": True, "puntos": [str(pk) for pk in actor.puntos_ids]}


def _id(valor):
    return "" if valor is None else str(valor)


def _fecha(valor):
    return int(valor.timestamp() * 1000) if valor else None


def _registro_ui(registro):
    datos = dict(registro.datos)
    for clave in {"punto", "producto"} & datos.keys():
        datos[clave] = _id(datos[clave])
    if "puntos" in datos:
        datos["puntos"] = [_id(pk) for pk in datos["puntos"]]
    return {"id": _id(registro.id), "activo": registro.activo, **datos}


def solicitud_ui(s):
    return {"id": str(s.pk), "pedido": str(s.pedido_id) if s.clase == "precio" else s.pedido_id,
            "estado": s.estado, "motivo": s.motivo, "punto": str(s.pedido.punto_id),
            "oferta": _id(s.oferta_id), "producto": _id(s.producto_id), "cantidad": s.cantidad,
            "nombre": s.producto.nombre if s.producto else "", "original": s.precio_original, "precio": s.precio}


def _pedido_minimo(pedido, ocupacion):
    return {"id": pedido.pk, "punto": _id(pedido.punto_id), "mesa": _id(ocupacion.mesa_id if ocupacion else None),
            "modalidad": pedido.modalidad, "confirmado": _fecha(pedido.confirmado),
            "ultimaMesa": _id(pedido.mesa_prevista_id), "anulado": pedido.estado == "anulado"}


def _venta(actor, punto, salida):
    ofertas = catalogo.listar_ofertas(actor, punto)
    imagenes = dict(db.Producto.objects.filter(id__in={o.producto_id for o in ofertas}).values_list("pk", "imagen"))
    ranking = db.Linea.objects.filter(pedido__punto_id=punto, pedido__estado="confirmado", pedido__naturaleza="venta")
    from django.db.models import Sum
    unidades = dict(ranking.values("oferta_id").annotate(n=Sum("cantidad")).values_list("oferta_id", "n"))
    salida["ofertas"] = [{"id": str(o.id), "punto": str(punto), "producto": str(o.producto_id), "precio": o.precio_clp,
                          "activo": True, "ranking": unidades.get(o.id, 0)} for o in ofertas]
    salida["productos"] = [{"opciones": opciones_cocina(o.nombre, o.tipo), "id": str(o.producto_id), "nombre": o.nombre, "tipo": o.tipo,
                            "imagen": imagenes[o.producto_id], "activo": True} for o in ofertas]
    ids_borradores = []
    for b in pedidos.listar_borradores(actor, punto):
        ids_borradores.append(b.id)
        salida["borradores"].append({"pedido": {
            "id": str(b.id), "lineas": [{"oferta": str(l.oferta_id), "cantidad": l.cantidad, "nota": l.observacion,
                                       "preparaciones": [{"cantidad": p.cantidad, "observacion": p.observacion}
                                                         for p in l.preparaciones]}
                                       for l in b.contenido.lineas], "modalidad": b.contenido.modalidad,
            "operacion": b.contenido.naturaleza, "mesa": _id(b.contenido.mesa_id),
            "trabajador": _id(b.contenido.trabajador_id)}, "punto": str(punto)})
    responsables = dict(db.Pedido.objects.filter(pk__in=ids_borradores).values_list("pk", "creado_por__nombre"))
    for borrador in salida["borradores"]:
        borrador["responsable"] = responsables[int(borrador["pedido"]["id"])] or "otra cuenta"
    precios = db.Solicitud.objects.filter(pedido_id__in=ids_borradores, clase="precio", estado__in=("pendiente", "aprobado"))
    salida["precios"] = [solicitud_ui(s) for s in precios.select_related("pedido", "producto")]
    salida["trabajadores"] = [{"id": str(pk), "nombre": nombre, "activo": True} for pk, nombre in
                               db.Trabajador.objects.filter(activo=True).order_by("nombre").values_list("pk", "nombre")]


def _mesas(actor, punto, salida):
    disponibles = mesas.listar_mesas(actor, punto)
    salida["mesas"] = [{"id": str(m.id), "codigo": m.codigo, "punto": str(punto), "activo": True,
                        "desde": _fecha(m.desde), "hasta": _fecha(m.hasta)} for m in disponibles]
    por_pedido = {m.pedido_id: m for m in disponibles if m.pedido_id}
    salida["pedidos"] = [{"id": p.pk, "punto": str(punto), "mesa": str(por_pedido[p.pk].id),
                          "pendiente": p.entrega_completa is None}
                         for p in db.Pedido.objects.filter(pk__in=por_pedido)]


def _caja(usuario, actor, punto, salida):
    fecha = timezone.localdate()
    hoy = db.Jornada.objects.filter(fecha=fecha)
    if not settings.TERMINAL_DEMO:
        hoy = hoy.filter(repeticion_demo=False)
    jornada = db.Jornada.objects.filter(abierta=True).first() or hoy.order_by("-id").first()
    abierta = bool(jornada and jornada.abierta)
    cerrada = bool(jornada and not jornada.abierta)
    salida["jornada"] = {"id": _id(jornada.pk if jornada else None), "fecha": (jornada.fecha if jornada else fecha).isoformat(),
                         "abierta": abierta, "cerradaHoy": cerrada,
                         "puedeIniciar": not abierta and (settings.TERMINAL_DEMO or not cerrada)}
    salida["cajasAbiertas"] = db.Caja.objects.filter(jornada=jornada, abierta=True).count() if jornada else 0
    resumen = cajas.obtener_caja(actor, punto, jornada.pk) if jornada else None
    if resumen:
        real = db.Caja.objects.get(pk=resumen.id)
        salida["cajas"].append({"id": str(resumen.id), "usuario": str(usuario.pk), "punto": str(punto),
            "fondo": resumen.fondo_clp, "abierta": resumen.abierta,
            "efectivo": resumen.ventas_efectivo_clp, "tarjeta": resumen.ventas_tarjeta_clp,
            "interno": resumen.consumo_interno_clp, "esperado": resumen.efectivo_esperado_clp,
            "contado": real.contado, "diferencia": real.diferencia, "motivo": real.motivo,
            "cerradaEnJornada": not real.abierta and real.jornada_id == (jornada.pk if jornada else None)})
    otra = db.Caja.objects.filter(cajero=usuario, abierta=True).exclude(punto_id=punto).first()
    if otra:
        salida["cajas"].append({"usuario": str(usuario.pk), "punto": str(otra.punto_id), "abierta": True})


def _atencion(actor, punto, vista, salida):
    if vista == "cocina":
        comandas = {t.pedido_id: t for t in tickets.consultar_tickets(actor, punto, "cocina", cola_cocina=True)}
        pedidos_por_id = db.Pedido.objects.in_bulk(comandas)
        filas = [pedidos_por_id[pk] for pk in comandas if pk in pedidos_por_id]
    else:
        filas = list(atencion.pedidos_para_entregas(actor, punto))
    ocupaciones = {o.pedido_id: o for o in db.Ocupacion.objects.filter(pedido__in=filas, hasta__isnull=True)}
    salida["mesas"] = [{"id": str(pk), "codigo": codigo} for pk, codigo in
                       db.Mesa.objects.filter(punto_id=punto).values_list("pk", "codigo")]
    for pedido in filas:
        fila = _pedido_minimo(pedido, ocupaciones.get(pedido.pk))
        if vista == "cocina":
            t = comandas[pedido.pk]
            fila.update({"folioCocina": t.folio, "listo": t.listo, "lineas": [
                {"nombre": l.nombre, "cantidad": l.cantidad, "nota": l.observacion, "tipo": "elaborado"} for l in t.lineas]})
        else:
            fila.update({"folios": [t.folio for t in pedido.tickets.all()], "lineas": [
                {"id": str(l.pk), "nombre": l.nombre, "tipo": l.tipo, "cantidad": l.cantidad, "entregado": l.entregado,
                 "nota": l.observacion, "preparaciones": l.preparaciones}
                for l in pedido.lineas.all()]})
        salida["pedidos"].append(fila)
    if vista == "entregas":
        salida["anulaciones"] = [solicitud_ui(s) for s in db.Solicitud.objects.filter(
            pedido__in=filas, clase="anulacion").select_related("pedido", "producto").order_by("creado")]


def estado_ui(usuario, actor, vista, punto):
    """Construye proyecciones limitadas por permiso, vista, punto y campo."""
    puntos_lista = catalogo.listar_puntos(actor)
    ids = [p[0] for p in puntos_lista]
    if punto is not None and punto not in ids:
        raise PermissionDenied("Selecciona un punto activo asignado.")
    punto = punto if punto is not None else next(iter(ids), None)
    salida = {"usuario": str(usuario.pk), "punto": _id(punto), "usuarios": [usuario_ui(usuario, actor)], "puntos": [
        {"id": str(pk), "nombre": nombre, "mesas": usa_mesas, "activo": True} for pk, nombre, usa_mesas in puntos_lista],
        **{s: [] for s in ("productos", "ofertas", "mesas", "trabajadores", "pedidos", "cajas",
                           "borradores", "precios", "anulaciones")}}
    if not vista:
        return salida
    permiso = VISTAS.get(vista)
    exigir_permiso(actor, permiso or "")
    if vista in {"venta", "mesas", "caja", "cocina", "entregas"} and punto is None:
        return salida
    if vista in {"venta", "mesas"}:
        _mesas(actor, punto, salida)
    if vista == "venta":
        _venta(actor, punto, salida)
        if actor.rol == "cajero":
            _caja(usuario, actor, punto, salida)
    if vista == "caja":
        _caja(usuario, actor, punto, salida)
    if vista in {"cocina", "entregas"}:
        _atencion(actor, punto, vista, salida)
    if vista == "administracion":
        for indice, recurso in {"productos": "producto", "puntos": "punto", "ofertas": "oferta",
                                "mesas": "mesa", "usuarios": "usuario", "trabajadores": "trabajador"}.items():
            salida[indice] = [_registro_ui(r) for r in administracion.listar_registros(actor, recurso)]
        salida["pedidos"] = [{"id": p.pk, "punto": str(p.punto_id), "total": p.total, "anulado": p.estado == "anulado"}
                             for p in db.Pedido.objects.exclude(estado="borrador").order_by("-confirmado")[:200]]
    if vista == "reportes":
        salida["puntos"] = [_registro_ui(r) for r in administracion.listar_registros(actor, "punto")]
    if vista == "autorizaciones":
        consultas = db.Solicitud.objects.select_related("pedido", "producto").order_by("creado")
        pendientes = list(consultas.filter(estado="pendiente")[:300])
        historial = list(consultas.exclude(estado="pendiente").order_by("-creado")[:100])
        for s in historial + pendientes:
            salida["precios" if s.clase == "precio" else "anulaciones"].append(solicitud_ui(s))
        salida["puntos"] = [_registro_ui(r) for r in administracion.listar_registros(actor, "punto")]
    return salida
