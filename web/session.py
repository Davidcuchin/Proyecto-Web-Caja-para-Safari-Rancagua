"""Controla expiración y revocación de sesiones de operación."""
import time
from django.conf import settings
from django.contrib.auth import logout
from django.urls import reverse

INACTIVIDAD = 15 * 60
ABSOLUTA = 8 * 60 * 60
REAUTENTICACION = 5 * 60


class SesionOperativa:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            now = int(time.time())
            sesion = request.session
            if (sesion.get("version") != request.user.version_sesion
                    or now - sesion.get("inicio", 0) >= ABSOLUTA):
                logout(request)
            elif now - sesion.get("actividad", 0) >= INACTIVIDAD:
                if settings.TERMINAL_DEMO:
                    if not sesion.get("terminal_bloqueada"):
                        sesion["terminal_bloqueada"] = True
                else:
                    logout(request)
            elif (now - sesion["actividad"] >= 30 and not sesion.get("terminal_bloqueada")
                  and not self._actualizacion_automatica(request)):
                sesion["actividad"] = now
        return self.get_response(request)

    @staticmethod
    def _actualizacion_automatica(request):
        return (request.method == "GET" and request.GET.get("actualizacion") == "auto"
                and request.path_info == reverse("estado")
                and request.GET.get("vista") in {"cocina", "entregas", "mesas"})
