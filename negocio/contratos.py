"""Contratos internos del dominio. No representan tablas ni rutas HTTP."""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

Rol = Literal["cajero", "mesero", "chef", "admin"]
TipoProducto = Literal["elaborado", "terminado", "actividad"]
Modalidad = Literal["retiro", "mesa"]
Naturaleza = Literal["venta", "interno"]
Medio = Literal["efectivo", "tarjeta"]
Destino = Literal["cocina", "barra", "comprobante"]
Recurso = Literal["producto", "punto", "oferta", "mesa", "usuario", "trabajador"]
ValorCampo = str | int | bool | tuple[int, ...]
CampoAuditable = str | int | bool | None


@dataclass(frozen=True, slots=True)
class Actor:
    usuario_id: int
    rol: Rol
    puntos_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class Sesion:
    usuario_id: int
    rol: Rol
    puntos_ids: tuple[int, ...]
    vence_en: datetime


@dataclass(frozen=True, slots=True)
class Oferta:
    id: int
    punto_id: int
    producto_id: int
    nombre: str
    tipo: TipoProducto
    precio_clp: int


@dataclass(frozen=True, slots=True)
class Preparacion:
    cantidad: int
    observacion: str = ""


@dataclass(frozen=True, slots=True)
class LineaEntrada:
    oferta_id: int
    cantidad: int
    observacion: str = ""
    autorizacion_id: int | None = None
    preparaciones: tuple[Preparacion, ...] = ()


@dataclass(frozen=True, slots=True)
class PedidoEntrada:
    punto_id: int
    modalidad: Modalidad
    naturaleza: Naturaleza
    lineas: tuple[LineaEntrada, ...]
    mesa_id: int | None = None
    trabajador_id: int | None = None
    borrador_id: int | None = None
    descartar: tuple[int, ...] = ()
    fila: str = ""


@dataclass(frozen=True, slots=True)
class PagoDeclarado:
    medio: Medio
    efectivo_recibido_clp: int | None = None


@dataclass(frozen=True, slots=True)
class LineaRevisada:
    oferta_id: int
    nombre: str
    cantidad: int
    precio_original_clp: int
    precio_aplicado_clp: int
    subtotal_clp: int
    observacion: str = ""
    preparaciones: tuple[Preparacion, ...] = ()


@dataclass(frozen=True, slots=True)
class Revision:
    total_clp: int
    vuelto_clp: int | None
    lineas: tuple[LineaRevisada, ...]


@dataclass(frozen=True, slots=True)
class Borrador:
    id: int
    responsable_id: int
    actualizado_en: datetime
    contenido: PedidoEntrada


@dataclass(frozen=True, slots=True)
class Confirmacion:
    pedido_id: int
    total_clp: int
    naturaleza: Naturaleza
    folios: tuple[str, ...]
    vuelto_clp: int | None
    registrado_en: datetime


@dataclass(frozen=True, slots=True)
class CajaResumen:
    id: int
    jornada_id: int
    punto_id: int
    fondo_clp: int
    ventas_efectivo_clp: int
    ventas_tarjeta_clp: int
    consumo_interno_clp: int
    efectivo_esperado_clp: int
    abierta: bool
    diferencia_clp: int | None = None


@dataclass(frozen=True, slots=True)
class Jornada:
    id: int
    fecha: date
    abierta: bool
    cajas_abiertas: int


@dataclass(frozen=True, slots=True)
class Solicitud:
    id: int
    clase: Literal["precio", "anulacion"]
    estado: Literal["pendiente", "aprobado", "rechazado", "vencido"]
    punto_id: int
    referencia_id: int
    solicitado_por: int
    motivo: str
    creado_en: datetime
    oferta_id: int | None = None
    cantidad: int | None = None
    precio_solicitado_clp: int | None = None


@dataclass(frozen=True, slots=True)
class MesaEstado:
    id: int
    codigo: str
    pedido_id: int | None
    desde: datetime | None = None
    hasta: datetime | None = None


@dataclass(frozen=True, slots=True)
class LineaAtencion:
    id: int
    nombre: str
    destino: Literal["cocina", "barra"]
    cantidad: int
    pendiente: int
    observacion: str


@dataclass(frozen=True, slots=True)
class PedidoAtencion:
    id: int
    modalidad: Modalidad
    mesa_codigo: str | None
    confirmado_en: datetime
    lineas: tuple[LineaAtencion, ...]
    folios: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Entrega:
    linea_id: int
    cantidad: int
    pendiente: int
    entrega_completa_en: datetime | None


@dataclass(frozen=True, slots=True)
class LineaTicket:
    nombre: str
    cantidad: int
    observacion: str = ""
    importe_clp: int | None = None


@dataclass(frozen=True, slots=True)
class Ticket:
    folio: str
    pedido_id: int
    destino: Destino
    emitido_en: datetime
    listo: bool
    version: int
    lineas: tuple[LineaTicket, ...]
    total_clp: int | None = None


@dataclass(frozen=True, slots=True)
class Registro:
    id: int
    recurso: Recurso
    activo: bool
    datos: dict[str, ValorCampo]


@dataclass(frozen=True, slots=True)
class Perfil:
    usuario_id: int
    cuenta: str
    nombre: str
    rol: Rol
    puntos_ids: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ProductoConsumido:
    producto_id: int
    nombre: str
    cantidad: int
    importe_clp: int


@dataclass(frozen=True, slots=True)
class ResumenPeriodo:
    ventas_clp: int
    cantidad_ventas: int
    consumo_clp: int
    cantidad_consumos: int
    ventas_anuladas: int
    promedio_entrega_segundos: float | None
    pedidos_completos: int
    pedidos_pendientes: int
    unidades_por_producto: tuple[tuple[int, int], ...]
    consumo_clp_por_trabajador: tuple[tuple[int, int], ...]
    productos_por_trabajador: dict[int, tuple[ProductoConsumido, ...]]
