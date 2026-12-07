"""Puntos y ofertas disponibles por perfil."""
from .contratos import Actor, Oferta, TipoProducto
from .identidad import exigir_permiso
from .models import Oferta as OfertaDB, Punto


def listar_puntos(actor: Actor) -> tuple[tuple[int, str, bool], ...]:
    """Devuelve ID, nombre y modalidad de cada punto activo asignado."""
    exigir_permiso(actor, "contexto")
    puntos = Punto.objects.filter(activo=True)
    if actor.rol != "admin":
        puntos = puntos.filter(pk__in=actor.puntos_ids)
    return tuple(puntos.values_list("id", "nombre", "mesas"))


def listar_ofertas(actor: Actor, punto_id: int, busqueda: str = "", tipo: TipoProducto | None = None) -> tuple[Oferta, ...]:
    """Consulta ofertas vigentes de un punto autorizado con filtros opcionales."""
    exigir_permiso(actor, "catalogo", punto_id)
    filas = OfertaDB.objects.filter(punto_id=punto_id, activo=True, producto__activo=True).select_related("producto")
    if busqueda:
        filas = filas.filter(producto__nombre__icontains=busqueda[:90])
    if tipo:
        filas = filas.filter(producto__tipo=tipo)
    return tuple(Oferta(o.pk, o.punto_id, o.producto_id, o.producto.nombre, o.producto.tipo, o.precio)
                 for o in filas.order_by("id"))
