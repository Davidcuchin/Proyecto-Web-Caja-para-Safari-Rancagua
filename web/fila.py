"""Menú público por punto. El acceso al pedido por código se reserva a caja."""
import json

import qrcode
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from qrcode.image.svg import SvgPathFillImage

from negocio import fila, models as db
from negocio.errores import Conflicto
from .views import origen


def _punto(pk):
    if not 0 < pk < 10**15:
        raise Http404
    return get_object_or_404(db.Punto, pk=pk, activo=True)


@require_safe
def qr(request, punto):
    url = request.build_absolute_uri(reverse("menu", args=[_punto(punto).pk]))
    imagen = qrcode.make(url, error_correction=qrcode.constants.ERROR_CORRECT_M, image_factory=SvgPathFillImage)
    return HttpResponse(imagen.to_string(), content_type="image/svg+xml")


@never_cache
@require_safe
def menu(request, punto):
    lugar = _punto(punto)
    ofertas = [{"id": o.pk, "nombre": o.producto.nombre, "tipo": o.producto.tipo,
                "imagen": o.producto.imagen, "precio": o.precio,
                "opciones": fila.opciones_cocina(o.producto.nombre, o.producto.tipo)}
               for o in fila.catalogo(lugar.pk)]
    return render(request, "web/menu.html", {"punto": lugar, "ofertas": ofertas, "maximo": fila.MAX_UNIDADES})


@never_cache
@require_POST
def generar(request, punto):
    _punto(punto)
    try:
        if request.content_type != "application/json" or len(request.body) > 32768:
            raise ValueError
        datos = json.loads(request.body)
        if not isinstance(datos, dict) or set(datos) != {"solicitud", "grupos"}:
            raise ValueError
        registro = fila.crear(punto, datos, origen(request))
    except ValidationError as error:
        return JsonResponse({"error": error.messages[0]}, status=409 if isinstance(error, Conflicto) else 400)
    except (ValueError, RecursionError, RequestDataTooBig):
        return JsonResponse({"error": "Revisa los productos seleccionados."}, status=400)
    return JsonResponse({"codigo": registro.codigo, "vence": registro.vence,
                         "lineas": [{k: l[k] for k in ("nombre", "precio", "cantidad", "nota", "preparaciones")}
                                    for l in registro.lineas]})
