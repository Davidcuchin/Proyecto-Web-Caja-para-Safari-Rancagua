from django.urls import path

from web import api, terminal, views

urlpatterns = [
    path("", views.operacion, name="operacion"),
    path("acceso/", views.acceso, name="acceso"),
    path("terminal/", terminal.pantalla, name="terminal"),
    path("terminal/pasar/", terminal.pasar_tarjeta, name="terminal-pasar"),
    path("terminal/bloquear/", terminal.bloquear, name="terminal-bloquear"),
    path("salir/", views.salir, name="salir"),
    path("api/estado/", api.estado, name="estado"),
    path("api/operaciones/<slug:nombre>/", api.operacion, name="api-operacion"),
]
