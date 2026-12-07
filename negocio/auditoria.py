"""Registro de eventos dentro de la transacción de cada servicio."""
from datetime import datetime

from .contratos import Actor, CampoAuditable
from .models import Auditoria


def registrar_evento(actor: Actor, instante: datetime, evento: str, entidad: str, entidad_id: int,
                     detalle: dict[str, CampoAuditable]) -> int:
    """Guarda campos de auditoría autorizados, sin credenciales ni datos de tarjeta."""
    permitidos = {"punto", "cantidad", "monto", "folio", "medio", "diferencia", "mesa", "rol", "motivo"}
    evento = Auditoria.objects.create(actor_id=actor.usuario_id, instante=instante, evento=evento, entidad=entidad,
                                      entidad_id=entidad_id, detalle={"version": 1, **{
                                          k: v for k, v in detalle.items() if k in permitidos
                                      }})
    return evento.pk
