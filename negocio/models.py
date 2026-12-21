"""Datos persistentes del punto de venta y restricciones de integridad."""
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

ROL = [("cajero", "Cajero"), ("mesero", "Mesero"), ("chef", "Chef"), ("admin", "Administrador")]
TIPO = [("elaborado", "Elaborado"), ("terminado", "Terminado"), ("actividad", "Actividad")]
MEDIO = [("efectivo", "Efectivo"), ("tarjeta", "Tarjeta")]
ESTADO_SOLICITUD = [(k, k.capitalize()) for k in ("pendiente", "aprobado", "rechazado", "vencido")]
DESTINO = [(k, k.capitalize()) for k in ("cocina", "barra", "comprobante")]


class Activo(models.Model):
    activo = models.BooleanField(default=True)

    class Meta:
        abstract = True


class Punto(Activo):
    nombre = models.CharField(max_length=90)
    mesas = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(Lower("nombre"), name="punto_nombre_unico")]


class Usuario(AbstractUser):
    nombre = models.CharField(max_length=90)
    rol = models.CharField(max_length=10, choices=ROL, default="cajero")
    puntos = models.ManyToManyField(Punto, related_name="usuarios", blank=True)
    version_sesion = models.PositiveIntegerField(default=0)
    semilla_mfa = models.CharField(max_length=256, blank=True)
    ultimo_totp = models.BigIntegerField(default=-1)

    class Meta:
        constraints = [models.UniqueConstraint(Lower("username"), name="cuenta_unica_sin_mayusculas")]


class LimiteAcceso(models.Model):
    clave = models.CharField(max_length=64, primary_key=True)
    inicio = models.DateTimeField()
    fallos = models.PositiveSmallIntegerField(default=0)
    bloqueado_hasta = models.DateTimeField(null=True)


class Producto(Activo):
    nombre = models.CharField(max_length=90)
    tipo = models.CharField(max_length=12, choices=TIPO)
    imagen = models.CharField(max_length=40, blank=True)


class Trabajador(Activo):
    nombre = models.CharField(max_length=90)
    codigo = models.CharField(max_length=90, unique=True)


class Oferta(Activo):
    punto = models.ForeignKey(Punto, on_delete=models.PROTECT)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    precio = models.PositiveBigIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["punto", "producto"], name="oferta_unica_en_punto"),
            models.CheckConstraint(condition=Q(precio__gt=0, precio__lte=999999999), name="oferta_precio_clp"),
        ]


class Mesa(Activo):
    codigo = models.CharField(max_length=2, validators=[RegexValidator(r"^[A-H][1-7]$")])
    punto = models.ForeignKey(Punto, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["punto", "codigo"], name="mesa_codigo_en_punto")]


class Jornada(models.Model):
    fecha = models.DateField(db_index=True)
    repeticion_demo = models.BooleanField(default=False)
    abierta = models.BooleanField(default=True)
    abierta_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")
    abierta_en = models.DateTimeField(auto_now_add=True)
    cerrada_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+", null=True)
    cerrada_en = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["abierta"], condition=Q(abierta=True), name="una_jornada_abierta"),
            models.UniqueConstraint(fields=["fecha"], condition=Q(repeticion_demo=False), name="jornada_normal_unica_fecha"),
        ]


class Caja(models.Model):
    jornada = models.ForeignKey(Jornada, on_delete=models.PROTECT)
    punto = models.ForeignKey(Punto, on_delete=models.PROTECT)
    cajero = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    fondo = models.PositiveBigIntegerField()
    abierta = models.BooleanField(default=True)
    abierta_en = models.DateTimeField(auto_now_add=True)
    cerrada_en = models.DateTimeField(null=True)
    contado = models.PositiveBigIntegerField(null=True)
    diferencia = models.BigIntegerField(null=True)
    motivo = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["jornada", "punto", "cajero"], name="caja_unica_por_turno_punto"),
            models.UniqueConstraint(fields=["cajero"], condition=Q(abierta=True), name="caja_abierta_unica_cajero"),
        ]


class Pedido(models.Model):
    punto = models.ForeignKey(Punto, on_delete=models.PROTECT)
    creado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, null=True)
    trabajador = models.ForeignKey(Trabajador, on_delete=models.PROTECT, null=True)
    mesa_prevista = models.ForeignKey(Mesa, on_delete=models.PROTECT, null=True, related_name="+")
    modalidad = models.CharField(max_length=8, choices=[("retiro", "Retiro"), ("mesa", "Mesa")])
    naturaleza = models.CharField(max_length=8, choices=[("venta", "Venta"), ("interno", "Consumo interno")])
    estado = models.CharField(max_length=12, choices=[(k, k.capitalize()) for k in ("borrador", "confirmado", "anulado")], default="borrador")
    total = models.PositiveBigIntegerField(default=0)
    clave = models.UUIDField(null=True, unique=True)
    huella = models.CharField(max_length=64, blank=True)
    actualizado = models.DateTimeField(auto_now=True)
    confirmado = models.DateTimeField(null=True)
    entrega_completa = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["punto", "estado", "confirmado"], name="pedido_consulta_punto")]
        constraints = [
            models.CheckConstraint(condition=Q(estado="borrador") | Q(caja__isnull=False, clave__isnull=False, confirmado__isnull=False),
                                   name="pedido_confirmacion_completa"),
            models.CheckConstraint(condition=(Q(estado="borrador") | Q(naturaleza="interno", trabajador__isnull=False)
                                               | Q(naturaleza="venta", trabajador__isnull=True)), name="pedido_trabajador_por_naturaleza"),
        ]


class AvisoPedido(models.Model):
    pedido = models.ForeignKey(Pedido, related_name="avisos", on_delete=models.CASCADE)
    endpoint = models.CharField(max_length=1024)
    p256dh = models.CharField(max_length=87)
    auth = models.CharField(max_length=22)
    ruta = models.CharField(max_length=100)
    creado = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pedido", "endpoint"], name="aviso_pedido_endpoint_unico")]


class Linea(models.Model):
    pedido = models.ForeignKey(Pedido, related_name="lineas", on_delete=models.PROTECT)
    oferta = models.ForeignKey(Oferta, on_delete=models.PROTECT)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT)
    nombre = models.CharField(max_length=90)
    tipo = models.CharField(max_length=12, choices=TIPO)
    cantidad = models.PositiveSmallIntegerField()
    observacion = models.CharField(max_length=200, blank=True)
    preparaciones = models.JSONField(default=list, blank=True)
    precio_original = models.PositiveBigIntegerField()
    precio = models.PositiveBigIntegerField()
    entregado = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["pedido", "oferta"], name="linea_oferta_unica"),
            models.CheckConstraint(condition=Q(cantidad__range=(1, 999), entregado__lte=F("cantidad")),
                                   name="linea_cantidad_entregada_valida"),
        ]


class Solicitud(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="solicitudes")
    solicitante = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")
    clase = models.CharField(max_length=9, choices=[("precio", "Precio"), ("anulacion", "Anulación")])
    estado = models.CharField(max_length=10, choices=ESTADO_SOLICITUD, default="pendiente")
    motivo = models.CharField(max_length=200)
    oferta = models.ForeignKey(Oferta, on_delete=models.PROTECT, null=True)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, null=True)
    cantidad = models.PositiveSmallIntegerField(null=True)
    precio_original = models.PositiveBigIntegerField(null=True)
    precio = models.PositiveBigIntegerField(null=True)
    creado = models.DateTimeField(auto_now_add=True)
    decidido = models.DateTimeField(null=True)
    decidido_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, null=True, related_name="+")
    motivo_decision = models.CharField(max_length=200, blank=True)

    class Meta:
        indexes = [models.Index(fields=["estado", "creado"], name="solicitud_estado_fecha")]
        constraints = [
            models.UniqueConstraint(fields=["pedido", "oferta"], condition=Q(clase="precio", estado="pendiente"), name="solicitud_precio_pendiente"),
            models.UniqueConstraint(fields=["pedido"], condition=Q(clase="anulacion", estado="pendiente"), name="solicitud_anulacion_pendiente"),
        ]


class Cobro(models.Model):
    pedido = models.OneToOneField(Pedido, on_delete=models.PROTECT)
    medio = models.CharField(max_length=8, choices=MEDIO)
    importe = models.PositiveBigIntegerField()
    recibido = models.PositiveBigIntegerField(null=True)


class Movimiento(models.Model):
    caja = models.ForeignKey(Caja, on_delete=models.PROTECT, related_name="movimientos")
    cobro = models.ForeignKey(Cobro, on_delete=models.PROTECT)
    actor = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    clase = models.CharField(max_length=7, choices=[("venta", "Venta"), ("reverso", "Reverso")])
    importe = models.PositiveBigIntegerField()
    reversa_a = models.OneToOneField("self", on_delete=models.PROTECT, null=True, related_name="+")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cobro", "clase"], name="movimiento_unico_por_cobro")]


class Ocupacion(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="ocupaciones")
    mesa = models.ForeignKey(Mesa, on_delete=models.PROTECT)
    asignada_por = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    desde = models.DateTimeField(auto_now_add=True)
    hasta = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["mesa"], condition=Q(hasta__isnull=True), name="una_ocupacion_por_mesa"),
            models.UniqueConstraint(fields=["pedido"], condition=Q(hasta__isnull=True), name="una_mesa_por_pedido"),
        ]


class Ticket(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="tickets")
    destino = models.CharField(max_length=12, choices=DESTINO)
    folio = models.CharField(max_length=50, unique=True)
    contenido = models.JSONField()
    creado = models.DateTimeField(auto_now_add=True)
    listo = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["pedido", "destino"], name="ticket_unico_por_destino")]


class Entrega(models.Model):
    linea = models.ForeignKey(Linea, on_delete=models.PROTECT)
    actor = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    cantidad = models.PositiveSmallIntegerField()
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(cantidad__gt=0), name="entrega_positiva")]


class Auditoria(models.Model):
    actor = models.ForeignKey(Usuario, on_delete=models.PROTECT)
    instante = models.DateTimeField()
    evento = models.CharField(max_length=50)
    entidad = models.CharField(max_length=25)
    entidad_id = models.PositiveBigIntegerField()
    detalle = models.JSONField()

    class Meta:
        indexes = [models.Index(fields=["entidad", "entidad_id", "instante"], name="auditoria_objeto_fecha")]


class PedidoFila(models.Model):
    """Selección temporal sin datos personales, caja, folios ni comanda."""
    punto = models.ForeignKey(Punto, on_delete=models.PROTECT)
    solicitud = models.UUIDField(unique=True)
    codigo = models.CharField(max_length=6, unique=True)
    lineas = models.JSONField()
    origen = models.CharField(max_length=64)
    vence = models.DateTimeField(db_index=True)
    venta = models.OneToOneField(Pedido, null=True, on_delete=models.PROTECT)

    class Meta:
        indexes = [models.Index(fields=["origen", "vence"], name="fila_origen_vence")]
