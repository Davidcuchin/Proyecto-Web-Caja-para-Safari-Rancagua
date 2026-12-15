"""Acceso con sesión Django y carga del punto de venta."""
import ipaddress
import os
import time

from django import forms
from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from negocio.identidad import cerrar_sesion, iniciar_sesion
from negocio.models import Usuario


class AccesoForm(forms.Form):
    cuenta = forms.CharField(label="Usuario", max_length=150, widget=forms.TextInput(attrs={"autocomplete": "username"}))
    contrasena = forms.CharField(label="Contraseña", max_length=4096, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    codigo = forms.RegexField(label="Código de autenticación", regex=r"^[0-9]{6}$", required=False, max_length=6,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "autocomplete": "one-time-code"}))


def origen(request):
    """Toma IP directa o el encabezado reservado establecido por Vercel."""
    valor = request.META.get("REMOTE_ADDR", "")
    if os.environ.get("VERCEL") == "1":
        valor = request.META.get("HTTP_X_VERCEL_FORWARDED_FOR", valor).split(",")[0].strip()
    try:
        return str(ipaddress.ip_address(valor))
    except ValueError:
        return "origen-desconocido"


def abrir_sesion_web(request, usuario):
    login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
    ahora = int(time.time())
    request.session.update({"inicio": ahora, "actividad": ahora, "confirmada": ahora,
                            "version": usuario.version_sesion})


def terminal_bloqueada(request):
    return settings.TERMINAL_DEMO and bool(request.session.get("terminal_bloqueada"))


@never_cache
@require_safe
def operacion(request):
    if settings.TERMINAL_DEMO and (not request.user.is_authenticated or terminal_bloqueada(request)):
        return redirect("terminal")
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    return render(request, "web/operacion.html", {"terminal_demo": settings.TERMINAL_DEMO})


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def acceso(request):
    if settings.TERMINAL_DEMO:
        return redirect("terminal")
    if request.user.is_authenticated:
        return redirect("operacion")
    form = AccesoForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            sesion = iniciar_sesion(form.cleaned_data["cuenta"], form.cleaned_data["contrasena"], origen(request),
                                    form.cleaned_data["codigo"])
        except PermissionDenied as exc:
            form.add_error(None, str(exc))
        else:
            usuario = Usuario.objects.get(pk=sesion.usuario_id)
            abrir_sesion_web(request, usuario)
            return redirect("operacion")
    return render(request, "web/acceso.html", {"form": form})


@require_POST
def salir(request):
    if request.session.session_key:
        cerrar_sesion(request.session.session_key)
    logout(request)
    return redirect("acceso")
