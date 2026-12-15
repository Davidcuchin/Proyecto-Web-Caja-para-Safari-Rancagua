"""Terminal académica con credenciales y datos de demostración."""
import time

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from negocio.auditoria import registrar_evento
from negocio.identidad import actor_de, iniciar_sesion, mfa_necesario
from negocio.models import Caja, Usuario

from .session import ABSOLUTA
from .views import AccesoForm, abrir_sesion_web, origen, terminal_bloqueada


def _exigir_terminal_demo():
    if not settings.TERMINAL_DEMO:
        raise Http404


def _cajas_abiertas():
    return Caja.objects.filter(abierta=True, jornada__abierta=True, jornada__fecha=timezone.localdate(),
                               punto__activo=True)


def _renderizar(request, tarjeta=None, form=None, error=""):
    if form is not None:
        form.fields["contrasena"].widget.attrs["autofocus"] = True
    return render(request, "web/terminal.html", {
        "tarjetas": Usuario.objects.filter(is_active=True).order_by("nombre", "pk"),
        "caja_abierta": _cajas_abiertas().select_related("punto").order_by("punto_id").first(),
        "tarjeta": tarjeta,
        "form": form,
        "pide_codigo": tarjeta is not None and mfa_necesario(tarjeta),
        "error": error,
    })


@never_cache
@require_safe
def pantalla(request):
    _exigir_terminal_demo()
    if request.user.is_authenticated and not terminal_bloqueada(request):
        return redirect("operacion")
    return _renderizar(request)


@never_cache
@require_POST
def bloquear(request):
    _exigir_terminal_demo()
    if request.user.is_authenticated:
        request.session["terminal_bloqueada"] = True
    return redirect("terminal")


@never_cache
@require_POST
def pasar_tarjeta(request):
    _exigir_terminal_demo()
    if request.user.is_authenticated and not terminal_bloqueada(request):
        return redirect("operacion")
    cuenta = request.POST.get("cuenta", "").strip().lower()
    tarjeta = Usuario.objects.filter(username=cuenta, is_active=True).first()
    if tarjeta is None:
        return _renderizar(request, error="La tarjeta seleccionada ya no está disponible.")

    ahora = int(time.time())
    habilitada_hasta = request.session.get("terminal_habilitada_hasta", 0)
    solicita_credenciales = (tarjeta.rol == "admin" or not request.user.is_authenticated
                            or ahora >= habilitada_hasta or not _cajas_abiertas().exists())
    if solicita_credenciales:
        if request.POST.get("validar") != "1":
            return _renderizar(request, tarjeta, AccesoForm(initial={"cuenta": cuenta}))
        form = AccesoForm(request.POST)
        if not form.is_valid():
            return _renderizar(request, tarjeta, form)
        try:
            iniciar_sesion(cuenta, form.cleaned_data["contrasena"], origen(request), form.cleaned_data["codigo"])
        except PermissionDenied as error:
            form.add_error(None, str(error))
            return _renderizar(request, tarjeta, form)
        tarjeta.refresh_from_db()
        habilitada_hasta = ahora + ABSOLUTA

    abrir_sesion_web(request, tarjeta)
    request.session.pop("terminal_bloqueada", None)
    request.session["terminal_habilitada_hasta"] = habilitada_hasta
    registrar_evento(actor_de(tarjeta), timezone.now(), "tarjeta_simulada", "usuario", tarjeta.pk, {"rol": tarjeta.rol})

    if tarjeta.rol != "cajero":
        return redirect("operacion")
    caja = _cajas_abiertas().filter(punto__usuarios=tarjeta).order_by("punto_id").first()
    if caja:
        return redirect(f"{reverse('operacion')}?punto={caja.punto_id}#venta")
    return redirect(f"{reverse('operacion')}#caja")
