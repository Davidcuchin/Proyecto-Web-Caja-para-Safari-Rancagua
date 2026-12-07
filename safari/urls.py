from django.urls import path

from web import api, views

urlpatterns = [
    path("", views.operacion, name="operacion"),
    path("acceso/", views.acceso, name="acceso"),
    path("salir/", views.salir, name="salir"),
    path("api/estado/", api.estado, name="estado"),
    path("api/operaciones/<slug:nombre>/", api.operacion, name="api-operacion"),
]
