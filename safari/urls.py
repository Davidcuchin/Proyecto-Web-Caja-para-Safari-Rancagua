from django.urls import path

from web import api, fila, seguimiento, terminal, views

urlpatterns = [
    path("", views.operacion, name="operacion"),
    path("acceso/", views.acceso, name="acceso"),
    path("terminal/", terminal.pantalla, name="terminal"),
    path("terminal/pasar/", terminal.pasar_tarjeta, name="terminal-pasar"),
    path("terminal/bloquear/", terminal.bloquear, name="terminal-bloquear"),
    path("salir/", views.salir, name="salir"),
    path("menu/<int:punto>/", fila.menu, name="menu"),
    path("menu/<int:punto>/qr.svg", fila.qr, name="menu-qr"),
    path("menu/<int:punto>/codigo/", fila.generar, name="menu-codigo"),
    path("pedido/sw.js", seguimiento.worker, name="seguimiento-worker"),
    path("pedido/<str:folio>/<str:token>/", seguimiento.pedido, name="seguimiento"),
    path("pedido/<str:folio>/<str:token>/estado/", seguimiento.estado, name="seguimiento-estado"),
    path("pedido/<str:folio>/<str:token>/avisos/", seguimiento.suscribir, name="seguimiento-avisos"),
    path("pedido/<str:folio>/<str:token>/qr.svg", seguimiento.qr, name="seguimiento-qr"),
    path("api/estado/", api.estado, name="estado"),
    path("api/operaciones/<slug:nombre>/", api.operacion, name="api-operacion"),
]
