"""Pruebas de integración del POS con el cliente Django."""
import json
import time
from base64 import urlsafe_b64encode
from datetime import timedelta
from importlib.util import find_spec
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from http_ece import decrypt
from requests import Response

from negocio import models as db

CLAVE_PRUEBA = "clave-exclusiva-de-integracion"
HASHERS_PRUEBA = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@override_settings(PASSWORD_HASHERS=HASHERS_PRUEBA, MFA_LOCAL=False, LOCAL=True)
class FlujosPOS(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.punto = db.Punto.objects.create(nombre="Restaurante", mesas=True)
        cls.otro = db.Punto.objects.create(nombre="Cafetería")
        cls.mesa1 = db.Mesa.objects.create(punto=cls.punto, codigo="A1")
        cls.mesa2 = db.Mesa.objects.create(punto=cls.punto, codigo="A2")
        cls.bebida = db.Oferta.objects.create(punto=cls.punto, precio=1500,
            producto=db.Producto.objects.create(nombre="Bebida", tipo="terminado"))
        cls.plato = db.Oferta.objects.create(punto=cls.punto, precio=5000,
            producto=db.Producto.objects.create(nombre="Hamburguesa", tipo="elaborado"))
        cls.trabajador = db.Trabajador.objects.create(nombre="Práctica", codigo="T1")
        cls.cuentas = {}
        for rol in ("cajero", "mesero", "chef", "admin"):
            usuario = db.Usuario.objects.create_user(username=rol, password=CLAVE_PRUEBA, rol=rol, nombre=rol.title())
            if rol != "admin":
                usuario.puntos.add(cls.punto)
            cls.cuentas[rol] = usuario

    def cliente(self, rol):
        cliente = Client()
        usuario = self.cuentas[rol]
        cliente.force_login(usuario)
        ahora = int(time.time())
        sesion = cliente.session
        sesion.update({"inicio": ahora, "actividad": ahora, "confirmada": ahora, "version": usuario.version_sesion})
        sesion.save()
        return cliente

    def operar(self, cliente, nombre, datos=None, estado=200):
        respuesta = cliente.post(reverse("api-operacion", args=[nombre]), datos or {}, content_type="application/json")
        self.assertEqual(respuesta.status_code, estado, respuesta.content[:400])
        return respuesta.json()

    def estado(self, cliente, vista="", punto=None):
        query = {"vista": vista}
        if punto:
            query["punto"] = punto
        return cliente.get(reverse("estado"), query)

    def abrir(self, cliente):
        jornada = self.operar(cliente, "abrir-jornada")
        caja = self.operar(cliente, "abrir-caja", {"punto": self.punto.pk, "jornada": jornada["id"], "fondo": 10000})
        return jornada["id"], caja["id"]

    def pedido(self, **datos):
        return {"punto": self.punto.pk, "modalidad": "retiro", "operacion": "venta",
                "lineas": [{"oferta": self.plato.pk, "cantidad": 2, "nota": "Sin cebolla"},
                           {"oferta": self.bebida.pk, "cantidad": 1}], **datos}

    def solicitud_confirmar(self, cajero, caja, pedido, pago=None):
        revision = self.operar(cajero, "revisar", {"pedido": pedido})
        return {"caja": caja, "pedido": pedido, "clave": str(uuid4()), "revision": revision["firma"],
                "pago": pago if pago is not None or pedido["operacion"] == "interno"
                else {"medio": "efectivo", "recibido": 20000}}

    def seleccion_fila(self):
        return {"solicitud": str(uuid4()), "grupos": [
            {"oferta": self.plato.pk, "cantidad": 1, "opciones": ["Sin tomate"]},
            {"oferta": self.plato.pk, "cantidad": 1, "opciones": ["Sin mayonesa"]},
            {"oferta": self.bebida.pk, "cantidad": 1, "opciones": []},
        ]}

    def test_fila_menu_publico_y_entrada_limitada(self):
        cliente = Client(enforce_csrf_checks=True)
        url = reverse("menu", args=[self.punto.pk])
        respuesta = cliente.get(url)
        self.assertContains(respuesta, "Sin tomate")
        self.assertNotContains(respuesta, "Práctica")
        self.assertContains(cliente.get(url + "qr.svg"), "<svg")
        self.assertNotContains(cliente.get(reverse("menu", args=[self.otro.pk])), "Hamburguesa")
        datos = self.seleccion_fila()
        ruta = url + "codigo/"
        self.assertEqual(cliente.post(ruta, datos, content_type="application/json").status_code, 403)
        opciones = {"content_type": "application/json", "HTTP_X_CSRFTOKEN": cliente.cookies["csrftoken"].value}
        for cambio in ({"cantidad": 0}, {"cantidad": 51}, {"cantidad": True}, {"precio": 1},
                       {"opciones": ["Texto libre"]}, {"opciones": [1]}, {"autorizacion": 1}):
            grupo = {**datos["grupos"][0], **cambio}
            self.assertEqual(cliente.post(ruta, {**datos, "grupos": [grupo]}, **opciones).status_code, 400)
        self.assertEqual(cliente.post(reverse("menu-codigo", args=[self.otro.pk]), datos, **opciones).status_code, 409)
        self.assertFalse(db.PedidoFila.objects.exists())
        db.Punto.objects.filter(pk=self.punto.pk).update(activo=False)
        self.assertEqual(cliente.get(url).status_code, 404)
        self.assertEqual(cliente.post(ruta, datos, **opciones).status_code, 404)

    def test_fila_cobro_unico_y_preparaciones(self):
        visitante = Client(enforce_csrf_checks=True)
        ruta = reverse("menu", args=[self.punto.pk])
        visitante.get(ruta)
        datos = self.seleccion_fila()
        with patch("negocio.fila.secrets.randbelow", return_value=123):
            for _ in range(2):
                respuesta = visitante.post(ruta + "codigo/", datos, content_type="application/json",
                                            HTTP_X_CSRFTOKEN=visitante.cookies["csrftoken"].value)
                self.assertEqual(respuesta.json()["codigo"], "000123")
        self.assertEqual(db.PedidoFila.objects.count(), 1)
        self.assertFalse(db.Pedido.objects.exists())
        self.assertFalse(db.Ticket.objects.exists())
        consulta = {"codigo": "000123", "punto": self.punto.pk}
        self.operar(Client(), "cargar-fila", consulta, 401)
        self.operar(self.cliente("mesero"), "cargar-fila", consulta, 403)
        self.cuentas["cajero"].puntos.add(self.otro)
        cajero = self.cliente("cajero")
        self.operar(cajero, "cargar-fila", {**consulta, "punto": self.otro.pk}, 409)
        self.operar(cajero, "cargar-fila", {**consulta, "codigo": "123"}, 400)
        _, caja = self.abrir(cajero)
        db.Oferta.objects.filter(pk=self.plato.pk).update(precio=5300)
        carga = self.operar(cajero, "cargar-fila", consulta)
        self.assertEqual(carga["cambios"], [{"nombre": "Hamburguesa", "antes": 5000, "ahora": 5300}])
        pedido = self.pedido(fila=carga["fila"], lineas=carga["lineas"])
        self.operar(cajero, "borrador", {"pedido": pedido}, 400)
        self.operar(cajero, "revisar", {"pedido": {**pedido, "operacion": "interno"}}, 400)
        cobro = self.solicitud_confirmar(cajero, caja, pedido)
        self.operar(cajero, "confirmar", {**cobro, "pago": {"medio": "efectivo", "recibido": 5}}, 400)
        self.assertFalse(db.PedidoFila.objects.get().venta_id)
        self.operar(cajero, "cargar-fila", consulta)
        venta = self.operar(cajero, "confirmar", cobro)
        self.assertEqual(venta["total_clp"], 12100)
        self.assertEqual(db.PedidoFila.objects.get().venta_id, venta["pedido_id"])
        self.assertEqual(venta, self.operar(cajero, "confirmar", cobro))
        self.operar(cajero, "confirmar", {**cobro, "clave": str(uuid4())}, 409)
        self.operar(cajero, "cargar-fila", consulta, 409)
        self.assertEqual(db.Cobro.objects.count(), 1)
        cocina = self.estado(self.cliente("chef"), "cocina").json()["pedidos"]
        self.assertEqual([l["nota"] for l in cocina[0]["lineas"]], ["Sin tomate", "Sin mayonesa"])

    def test_fila_caducidad_colisiones_y_catalogo(self):
        ruta = reverse("menu-codigo", args=[self.punto.pk])
        with patch("negocio.fila.secrets.randbelow", side_effect=[42, 42, 43]):
            for codigo in ("000042", "000043"):
                self.assertEqual(Client().post(ruta, self.seleccion_fila(), content_type="application/json").json()["codigo"], codigo)
        cajero = self.cliente("cajero")
        _, caja = self.abrir(cajero)
        consulta = {"punto": self.punto.pk, "codigo": "000042"}
        carga = self.operar(cajero, "cargar-fila", consulta)
        cobro = self.solicitud_confirmar(cajero, caja, self.pedido(fila=carga["fila"], lineas=carga["lineas"]))
        db.PedidoFila.objects.filter(codigo="000042").update(vence=timezone.now() - timedelta(seconds=1))
        self.operar(cajero, "cargar-fila", consulta, 409)
        self.operar(cajero, "confirmar", cobro, 409)
        db.Oferta.objects.filter(pk=self.plato.pk).update(activo=False)
        self.operar(cajero, "cargar-fila", {**consulta, "codigo": "000043"}, 409)
        self.assertFalse(db.Cobro.objects.exists())

    def test_sesion_real_y_revocacion(self):
        cliente = Client(enforce_csrf_checks=True)
        self.assertEqual(self.estado(cliente).status_code, 401)
        self.assertRedirects(cliente.get("/"), "/acceso/?next=/")
        acceso = cliente.get("/acceso/")
        self.assertContains(acceso, "Código de autenticación")
        credenciales = {"cuenta": "cajero", "contrasena": CLAVE_PRUEBA}
        self.assertEqual(cliente.post("/acceso/", credenciales).status_code, 403)
        credenciales["csrfmiddlewaretoken"] = cliente.cookies["csrftoken"].value
        self.assertRedirects(cliente.post("/acceso/", credenciales), "/")
        self.assertContains(cliente.get("/"), "Cargando punto de venta")
        perfil = self.estado(cliente, "perfil").json()["usuarios"][0]
        self.assertEqual(perfil["rol"], "cajero")
        self.assertEqual(cliente.post("/api/operaciones/abrir-jornada/", {}, content_type="application/json").status_code, 403)
        db.Usuario.objects.filter(pk=self.cuentas["cajero"].pk).update(version_sesion=1)
        self.assertEqual(self.estado(cliente).status_code, 401)

    @override_settings(TERMINAL_DEMO=True, LOCAL=False, MFA_EXEMPT_ACCOUNT="")
    def test_terminal_simulada_releva_cajero_y_mantiene_fondo(self):
        pedro = db.Usuario.objects.create_user(username="pedro", nombre="Pedro", rol="cajero", password=CLAVE_PRUEBA)
        pedro.puntos.add(self.punto)
        cliente = Client()
        pasar = reverse("terminal-pasar")
        bloquear = reverse("terminal-bloquear")

        self.assertRedirects(cliente.get("/"), reverse("terminal"))
        self.assertContains(cliente.get(reverse("terminal")), "Caja cerrada")
        self.assertContains(cliente.post(pasar, {"cuenta": "cajero"}), 'name="contrasena"')
        self.assertEqual(self.estado(cliente).status_code, 401)
        respuesta = cliente.post(pasar, {"cuenta": "cajero", "contrasena": CLAVE_PRUEBA, "validar": "1"})
        self.assertRedirects(respuesta, "/#caja", fetch_redirect_response=False)
        _, caja_id = self.abrir(cliente)
        self.assertContains(cliente.get("/"), "Volver a espera")

        self.assertRedirects(cliente.post(bloquear), reverse("terminal"))
        self.assertContains(cliente.get(reverse("terminal")), "Caja abierta")
        self.assertRedirects(cliente.get("/"), reverse("terminal"))
        self.assertEqual(self.estado(cliente).status_code, 423)
        self.operar(cliente, "abrir-jornada", estado=423)

        self.assertContains(cliente.post(pasar, {"cuenta": "admin"}), 'name="codigo"')
        respuesta = cliente.post(pasar, {"cuenta": "admin", "contrasena": CLAVE_PRUEBA, "validar": "1"})
        self.assertContains(respuesta, "No se pudo iniciar")
        self.assertEqual(self.estado(cliente).status_code, 423)
        self.assertRedirects(cliente.post(pasar, {"cuenta": "pedro"}),
                             f"/?punto={self.punto.pk}#venta", fetch_redirect_response=False)
        datos = self.estado(cliente, "venta").json()
        self.assertEqual((datos["usuario"], datos["cajas"][0]["fondo"]), (str(pedro.pk), 10000))
        venta = self.operar(cliente, "confirmar", self.solicitud_confirmar(cliente, caja_id, self.pedido()))
        self.assertEqual(venta["vuelto_clp"], 8500)
        self.assertEqual(db.Movimiento.objects.get(clase="venta").actor_id, pedro.pk)
        self.assertEqual(db.Caja.objects.count(), 1)
        self.assertEqual(db.Caja.objects.get().cajero_id, self.cuentas["cajero"].pk)

    @override_settings(TERMINAL_DEMO=False)
    def test_terminal_simulada_no_se_publica_en_modo_normal(self):
        cliente = Client()
        self.assertEqual(cliente.get(reverse("terminal")).status_code, 404)
        self.assertEqual(cliente.post(reverse("terminal-pasar"), {"cuenta": "cajero"}).status_code, 404)
        self.assertEqual(self.estado(cliente).status_code, 401)

    def test_sesion_expira_por_inactividad(self):
        cliente = self.cliente("cajero")
        sesion = cliente.session
        sesion["actividad"] = int(time.time()) - 901
        sesion.save()
        self.assertEqual(self.estado(cliente).status_code, 401)

    def test_actualizacion_automatica_no_extiende_la_sesion(self):
        cliente = self.cliente("chef")
        ahora = int(time.time())
        sesion = cliente.session
        sesion["actividad"] = ahora - 60
        sesion.save()
        consulta = {"vista": "cocina", "actualizacion": "auto"}
        self.assertEqual(cliente.get(reverse("estado"), consulta).status_code, 200)
        self.assertEqual(cliente.session["actividad"], ahora - 60)
        self.assertEqual(self.estado(cliente, "cocina").status_code, 200)
        self.assertGreaterEqual(cliente.session["actividad"], ahora)

    def test_bloqueo_por_fallos_y_mfa_administrativo(self):
        cliente = Client()
        self.assertContains(cliente.post("/acceso/", {"cuenta": "admin", "contrasena": CLAVE_PRUEBA},
            REMOTE_ADDR="192.0.2.20"), "No se pudo iniciar")
        for _ in range(5):
            cliente.post("/acceso/", {"cuenta": "cajero", "contrasena": "inválida"}, REMOTE_ADDR="192.0.2.10")
        respuesta = cliente.post("/acceso/", {"cuenta": "cajero", "contrasena": CLAVE_PRUEBA}, REMOTE_ADDR="192.0.2.11")
        self.assertContains(respuesta, "temporalmente bloqueado")

    @override_settings(LOCAL=False, MFA_EXEMPT_ACCOUNT="ana")
    def test_excepcion_mfa_de_cuenta_operativa_en_produccion(self):
        db.Usuario.objects.filter(pk=self.cuentas["cajero"].pk).update(
            username="ana", semilla_mfa="semilla-vinculada")
        datos = {"cuenta": "ana", "contrasena": CLAVE_PRUEBA}
        self.assertContains(Client().post("/acceso/", {**datos, "contrasena": "inválida"}), "No se pudo iniciar")
        self.assertRedirects(Client().post("/acceso/", datos), "/")
        self.assertContains(Client().post("/acceso/", {**datos, "cuenta": "mesero"}), "No se pudo iniciar")

        with self.settings(MFA_EXEMPT_ACCOUNT="admin"):
            self.assertContains(Client().post("/acceso/", {**datos, "cuenta": "admin"}), "No se pudo iniciar")

    @skipUnless(find_spec("pyotp") and find_spec("cryptography"), "Requiere las dependencias de MFA.")
    def test_mfa_totp_valido_y_codigo_reutilizado(self):
        import pyotp
        from cryptography.fernet import Fernet

        id_admin = self.cuentas["admin"].pk
        clave_cifrado = Fernet.generate_key()
        semilla = pyotp.random_base32()
        cifrada = Fernet(clave_cifrado).encrypt(semilla.encode()).decode()
        db.Usuario.objects.filter(pk=id_admin).update(semilla_mfa=cifrada)
        ahora = timezone.now()
        datos = {"cuenta": "admin", "contrasena": CLAVE_PRUEBA, "codigo": pyotp.TOTP(semilla).at(ahora)}

        with self.settings(MFA_ENCRYPTION_KEY=clave_cifrado.decode()), patch("negocio.identidad.timezone.now", return_value=ahora):
            client = Client()
            self.assertRedirects(client.post("/acceso/", datos), "/")
            self.assertEqual(self.estado(client, "administracion").status_code, 200)
            self.assertContains(Client().post("/acceso/", datos), "No se pudo iniciar")

    def test_roles_y_puntos(self):
        mesero = self.cliente("mesero")
        self.operar(mesero, "abrir-jornada", estado=403)
        self.operar(mesero, "revisar", {"pedido": self.pedido()}, estado=403)
        self.assertEqual(self.estado(mesero, "venta", self.otro.pk).status_code, 403)
        self.assertEqual(self.estado(mesero, "reportes").status_code, 403)
        chef = self.cliente("chef")
        self.assertEqual(self.estado(chef, "venta").status_code, 403)
        self.assertEqual(self.estado(chef, "cocina").status_code, 200)
        self.operar(chef, "comprobante", {"folio": "1-COMPROBANTE"}, estado=403)

    def test_venta_idempotente_y_arqueo(self):
        cajero = self.cliente("cajero")
        jornada, caja = self.abrir(cajero)
        self.operar(cajero, "cerrar-jornada", {"jornada": jornada}, estado=409)
        datos = self.solicitud_confirmar(cajero, caja, self.pedido())
        venta = self.operar(cajero, "confirmar", datos)
        self.assertEqual((venta["total_clp"], venta["vuelto_clp"]), (11500, 8500))
        self.assertEqual(venta, self.operar(cajero, "confirmar", datos))
        self.assertEqual((db.Pedido.objects.count(), db.Cobro.objects.count(), db.Movimiento.objects.count()), (1, 1, 1))
        self.assertEqual(len(venta["folios"]), 3)
        self.operar(cajero, "confirmar", {**datos, "pago": {"medio": "tarjeta"}}, estado=409)
        resumen = self.estado(cajero, "caja").json()["cajas"][0]
        self.assertEqual((resumen["esperado"], resumen["efectivo"]), (21500, 11500))
        self.operar(cajero, "cerrar-caja", {"caja": caja, "contado": 21000}, estado=400)
        cierre = self.operar(cajero, "cerrar-caja", {"caja": caja, "contado": 21000, "motivo": "Diferencia de práctica"})
        self.assertEqual(cierre["diferencia_clp"], -500)
        self.operar(cajero, "cerrar-jornada", {"jornada": jornada})
        self.assertEqual(venta, self.operar(cajero, "confirmar", datos))

    @override_settings(TERMINAL_DEMO=False)
    def test_jornada_normal_no_reabre_fecha_cerrada(self):
        cajero = self.cliente("cajero")
        jornada, caja = self.abrir(cajero)
        self.assertEqual(self.operar(cajero, "abrir-jornada")["id"], jornada)
        self.operar(cajero, "cerrar-caja", {"caja": caja, "contado": 10000})
        self.operar(cajero, "cerrar-jornada", {"jornada": jornada})
        estado = self.estado(cajero, "caja").json()["jornada"]
        self.assertTrue(estado["cerradaHoy"])
        self.assertFalse(estado["puedeIniciar"])
        self.operar(cajero, "abrir-jornada", estado=409)
        self.assertEqual(db.Jornada.objects.count(), 1)

    @override_settings(TERMINAL_DEMO=True)
    def test_tres_jornadas_demo_mismo_dia_conservan_ventas_y_cierres(self):
        cajero = self.cliente("cajero")
        jornadas, cajas = [], []
        # La primera jornada reproduce la estructura histórica anterior al cambio.
        with self.settings(TERMINAL_DEMO=False):
            jornada, caja = self.abrir(cajero)
        for numero in range(3):
            if numero:
                previa = self.estado(cajero, "caja").json()
                self.assertTrue(previa["jornada"]["cerradaHoy"])
                self.assertTrue(previa["jornada"]["puedeIniciar"])
                jornada = self.operar(cajero, "abrir-jornada")["id"]
                nueva = self.estado(cajero, "caja").json()
                self.assertTrue(nueva["jornada"]["abierta"])
                self.assertEqual(nueva["cajas"], [])
                caja = self.operar(cajero, "abrir-caja", {
                    "punto": self.punto.pk, "jornada": jornada, "fondo": 10000 + numero})["id"]
            jornadas.append(jornada)
            cajas.append(caja)
            self.assertEqual(self.operar(cajero, "abrir-jornada")["id"], jornada)
            self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido(modalidad="retiro", lineas=[{"oferta": self.bebida.pk, "cantidad": 1}])))
            resumen = self.estado(cajero, "caja").json()["cajas"][0]
            self.assertEqual((resumen["fondo"], resumen["efectivo"]), (10000 + numero, 1500))
            self.operar(cajero, "cerrar-jornada", {"jornada": jornada}, estado=409)
            self.operar(cajero, "cerrar-caja", {"caja": caja, "contado": 11500 + numero})
            self.operar(cajero, "cerrar-jornada", {"jornada": jornada})
        self.assertEqual(len(set(jornadas)), 3)
        self.assertEqual(len(set(cajas)), 3)
        self.assertEqual(db.Jornada.objects.filter(fecha=timezone.localdate(), abierta=False).count(), 3)
        self.assertEqual(db.Jornada.objects.filter(repeticion_demo=True).count(), 2)
        self.assertEqual(db.Pedido.objects.count(), 3)
        self.assertEqual(db.Cobro.objects.count(), 3)
        self.assertEqual(db.Movimiento.objects.count(), 3)
        self.assertEqual(list(db.Caja.objects.order_by("id").values_list("contado", flat=True)),
                         [11500, 11501, 11502])

    def test_comprobante_qr_consulta_solo_la_venta_y_expira(self):
        cajero = self.cliente("cajero")
        _, caja = self.abrir(cajero)
        primera = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido()))
        segunda = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido()))
        comprobante = primera["comprobante"]
        self.assertEqual(comprobante["folio"], f'{primera["pedido_id"]}-COMPROBANTE')
        self.assertEqual(comprobante["lineas"][0]["nombre"], "Hamburguesa")

        visitante = Client()
        pagina = visitante.get(comprobante["enlace"])
        self.assertContains(pagina, "En preparación")
        self.assertContains(pagina, comprobante["folio"])
        self.assertEqual(pagina["Referrer-Policy"], "no-referrer")
        qr = visitante.get(comprobante["qr"])
        self.assertContains(qr, "<svg")
        self.assertEqual(qr["Content-Type"], "image/svg+xml")
        enlace_falso = comprobante["enlace"].replace(comprobante["folio"], segunda["comprobante"]["folio"])
        self.assertEqual(visitante.get(enlace_falso).status_code, 404)
        self.assertEqual(visitante.get(comprobante["enlace"] + "estado/").json()["estado"], "preparando")
        self.operar(self.cliente("chef"), "preparar", {"folio": f'{primera["pedido_id"]}-COCINA'})
        self.assertEqual(visitante.get(comprobante["enlace"] + "estado/").json()["estado"], "listo")
        db.Pedido.objects.filter(pk=primera["pedido_id"]).update(confirmado=timezone.now() - timedelta(days=2))
        self.assertEqual(visitante.get(comprobante["enlace"]).status_code, 404)
        self.assertEqual(visitante.get(comprobante["qr"]).status_code, 404)

    def test_aviso_se_registra_con_csrf_y_solo_se_envia_una_vez(self):
        def base64(valor):
            return urlsafe_b64encode(valor).decode().rstrip("=")

        privada = ec.generate_private_key(ec.SECP256R1())
        publica = privada.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        clave = base64(privada.private_numbers().private_value.to_bytes(32, "big"))
        auth = b"0123456789abcdef"
        with self.settings(SAFARI_PUSH_PRIVATE_KEY=clave, SAFARI_PUSH_CONTACT="mailto:demo@example.org"):
            cajero = self.cliente("cajero")
            _, caja = self.abrir(cajero)
            venta = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido()))
            enlace = venta["comprobante"]["enlace"]
            ruta = enlace + "avisos/"
            visitante = Client(enforce_csrf_checks=True)
            self.assertContains(visitante.get(enlace), "Avísame cuando esté listo")
            token = visitante.cookies["csrftoken"].value
            datos = {"endpoint": "https://fcm.googleapis.com/fcm/send/suscripcion-de-prueba",
                     "keys": {"p256dh": base64(publica), "auth": base64(auth)}}
            self.assertEqual(visitante.post(ruta, datos, content_type="application/json").status_code, 403)
            cabeceras = {"content_type": "application/json", "HTTP_X_CSRFTOKEN": token}
            mal = {**datos, "endpoint": "https://example.org/endpoint"}
            self.assertEqual(visitante.post(ruta, mal, **cabeceras).status_code, 400)
            for _ in range(2):
                self.assertEqual(visitante.post(ruta, datos, **cabeceras).status_code, 200)
            self.assertEqual(db.AvisoPedido.objects.count(), 1)

            chef = self.cliente("chef")
            folio = f'{venta["pedido_id"]}-COCINA'
            respuesta_push = Response()
            respuesta_push.status_code = 201
            with patch("negocio.seguimiento._SesionPush.send", return_value=respuesta_push) as push:
                with self.captureOnCommitCallbacks(execute=True):
                    self.operar(chef, "preparar", {"folio": folio})
                    self.operar(chef, "preparar", {"folio": folio})
                push.assert_called_once()
                solicitud = push.call_args.args[0]
                self.assertEqual(solicitud.url, datos["endpoint"])
                self.assertFalse(push.call_args.kwargs["allow_redirects"])
                aviso = json.loads(decrypt(solicitud.body, private_key=privada, auth_secret=auth, version="aes128gcm"))
                self.assertEqual(aviso["ruta"], enlace)
                self.assertEqual(aviso["titulo"], f'Tu pedido #{venta["pedido_id"]} está listo')
                self.assertEqual(db.AvisoPedido.objects.count(), 0)
                self.assertEqual(visitante.post(ruta, datos, **cabeceras).json()["estado"], "listo")

    def test_reintentos_push_solo_para_errores_transitorios(self):
        from negocio.seguimiento import _enviar_aviso
        from pywebpush import WebPushException
        aviso = db.AvisoPedido(pedido_id=123)
        for estado, intentos in ((503, 2), (410, 1), (401, 1), (429, 1)):
            fallo = Response()
            fallo.status_code = estado
            with self.subTest(estado=estado), self.assertLogs("negocio.seguimiento", "WARNING"):
                with patch("negocio.seguimiento.webpush", side_effect=[WebPushException("prueba", response=fallo), None]) as enviar:
                    _enviar_aviso(None, aviso, "prueba", None)
                    self.assertEqual(enviar.call_count, intentos)
                    self.assertEqual(enviar.call_args.kwargs["headers"]["Urgency"], "high")

    def test_cocina_conserva_comanda_lista_si_falla_el_servicio_de_avisos(self):
        cajero = self.cliente("cajero")
        _, caja = self.abrir(cajero)
        venta = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido()))
        pedido_id = venta["pedido_id"]
        db.AvisoPedido.objects.create(pedido_id=pedido_id, endpoint="https://fcm.googleapis.com/fcm/send/prueba")
        chef = self.cliente("chef")
        enlace = venta["comprobante"]["enlace"] + "estado/"

        with patch("negocio.atencion.enviar_avisos", side_effect=RuntimeError("Proveedor de prueba no disponible")) as enviar:
            with self.assertLogs(level="ERROR"):
                with self.captureOnCommitCallbacks(execute=True):
                    comanda = self.operar(chef, "preparar", {"folio": f"{pedido_id}-COCINA"})
            self.assertTrue(comanda["listo"])
            self.assertEqual(Client().get(enlace).json()["estado"], "listo")
            with self.captureOnCommitCallbacks(execute=True):
                for linea in db.Linea.objects.filter(pedido_id=pedido_id):
                    self.operar(cajero, "entregar", {"linea": linea.pk, "cantidad": linea.cantidad})
            self.assertEqual(Client().get(enlace).json()["estado"], "entregado")
            enviar.assert_called_once_with(pedido_id)

    def test_precio_obsoleto_y_rollback(self):
        cajero = self.cliente("cajero")
        _, caja = self.abrir(cajero)
        datos = self.solicitud_confirmar(cajero, caja, self.pedido())
        db.Oferta.objects.filter(pk=self.plato.pk).update(precio=5100)
        self.operar(cajero, "confirmar", datos, estado=409)
        datos = self.solicitud_confirmar(cajero, caja, self.pedido())
        with patch("negocio.pedidos.generar_tickets", side_effect=RuntimeError("falla de prueba")):
            with self.assertRaises(RuntimeError):
                self.operar(cajero, "confirmar", datos)
        self.assertFalse(db.Pedido.objects.exists())
        self.assertFalse(db.Movimiento.objects.exists())
        self.assertEqual(self.operar(cajero, "confirmar", datos)["total_clp"], 11700)

    def test_borrador_y_aprobacion_vinculada_a_cantidad(self):
        cajero, mesero, admin = (self.cliente(rol) for rol in ("cajero", "mesero", "admin"))
        _, caja = self.abrir(cajero)
        pedido = self.pedido()
        pedido["id"] = self.operar(mesero, "borrador", {"pedido": pedido})["id"]
        solicitud = self.operar(mesero, "precio", {"pedido": pedido, "oferta": self.plato.pk,
                                 "cantidad": 2, "precio": 4000, "motivo": "Convenio de práctica"})
        decision = {"id": solicitud["solicitud"], "aprobar": True, "motivo": "Autorizado"}
        sesion = admin.session
        sesion["confirmada"] = int(time.time()) - 301
        sesion.save()
        self.assertEqual(self.operar(admin, "resolver", decision, estado=403)["codigo"], "reauth")
        admin = self.cliente("admin")
        self.operar(admin, "resolver", decision)
        contexto = self.estado(cajero, "venta").json()
        self.assertEqual(contexto["precios"][0]["estado"], "aprobado")
        pedido["lineas"][0]["autorizacion"] = solicitud["solicitud"]
        self.assertEqual(self.operar(cajero, "revisar", {"pedido": pedido})["total_clp"], 9500)
        pedido["lineas"][0]["cantidad"] = 3
        self.operar(cajero, "revisar", {"pedido": pedido}, estado=409)
        del pedido["lineas"][0]["autorizacion"]
        self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, pedido))
        self.assertEqual(db.Solicitud.objects.get(pk=solicitud["solicitud"]).estado, "vencido")

    def test_mesas_cocina_entregas_y_copia(self):
        cajero, mesero, chef = (self.cliente(rol) for rol in ("cajero", "mesero", "chef"))
        _, caja = self.abrir(cajero)
        pedido = self.pedido(modalidad="mesa", mesa=self.mesa1.pk)
        venta = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, pedido))
        pk = venta["pedido_id"]
        self.operar(cajero, "revisar", {"pedido": pedido}, estado=409)
        self.operar(mesero, "trasladar", {"pedido": pk, "mesa": self.mesa2.pk})
        self.operar(mesero, "liberar", {"pedido": pk}, estado=409)
        comanda = self.estado(chef, "cocina").json()["pedidos"][0]
        self.assertEqual(comanda["mesa"], str(self.mesa2.pk))
        self.assertEqual(len(comanda["lineas"]), 1)
        self.assertNotIn("total", comanda)
        self.assertNotIn("precio", comanda["lineas"][0])
        self.operar(chef, "preparar", {"folio": comanda["folioCocina"]})
        self.assertTrue(self.estado(chef, "cocina").json()["pedidos"][0]["listo"])
        for linea in db.Linea.objects.filter(pedido_id=pk):
            self.operar(cajero, "entregar", {"linea": linea.pk, "cantidad": linea.cantidad + 1}, estado=409)
            for saldo in reversed(range(linea.cantidad)):
                entrega = self.operar(cajero, "entregar", {"linea": linea.pk, "cantidad": 1})
                self.assertEqual(entrega["pendiente"], saldo)
        self.operar(mesero, "liberar", {"pedido": pk})
        self.assertFalse(db.Ocupacion.objects.filter(hasta__isnull=True).exists())
        mesas = {m["codigo"]: m for m in self.estado(mesero, "mesas").json()["mesas"]}
        for codigo in ("A1", "A2"):
            self.assertIsNotNone(mesas[codigo]["desde"])
            self.assertGreaterEqual(mesas[codigo]["hasta"], mesas[codigo]["desde"])
        copia = self.operar(cajero, "comprobante", {"folio": f"{pk}-COMPROBANTE"})
        self.assertEqual(copia["total_clp"], 11500)
        self.assertEqual(db.Cobro.objects.count(), 1)

    def test_pedidos_pendientes_permanecen_en_la_cola(self):
        cajero, chef = (self.cliente(rol) for rol in ("cajero", "chef"))
        _, caja = self.abrir(cajero)
        registro = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido()))
        ahora = timezone.now()
        otros = db.Pedido.objects.bulk_create([
            db.Pedido(punto=self.punto, caja_id=caja, creado_por=self.cuentas["cajero"], estado="confirmado",
                      modalidad="retiro", naturaleza="venta", confirmado=ahora, entrega_completa=ahora, clave=uuid4())
            for _ in range(305)
        ])
        db.Ticket.objects.bulk_create([
            db.Ticket(pedido=p, destino="cocina", folio=f"{p.pk}-COCINA", listo=ahora,
                      contenido={"version": 1, "lineas": [{"nombre": "Hamburguesa", "cantidad": 1}]})
            for p in otros
        ])
        for cliente, vista in ((chef, "cocina"), (cajero, "entregas")):
            with self.subTest(vista=vista):
                pedidos = self.estado(cliente, vista).json()["pedidos"]
                self.assertEqual((pedidos[0]["id"], len(pedidos)), (registro["pedido_id"], 201))

    def test_reactivar_mesa_preserva_codigo_e_historial(self):
        admin, cajero = (self.cliente(rol) for rol in ("admin", "cajero"))
        _, caja = self.abrir(cajero)
        pedido = self.pedido(modalidad="mesa", mesa=self.mesa1.pk)
        venta = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, pedido))
        for linea in db.Linea.objects.filter(pedido_id=venta["pedido_id"]):
            self.operar(cajero, "entregar", {"linea": linea.pk, "cantidad": linea.cantidad})
        self.operar(cajero, "liberar", {"pedido": venta["pedido_id"]})
        self.operar(admin, "anular-registro", {"recurso": "mesa", "id": self.mesa1.pk, "motivo": "Temporada baja"})
        self.operar(cajero, "reactivar-mesa", {"id": self.mesa1.pk}, estado=403)
        respuesta = self.operar(admin, "reactivar-mesa", {"id": self.mesa1.pk})
        self.assertEqual((respuesta["id"], respuesta["activo"]), (self.mesa1.pk, True))
        self.assertEqual(db.Ocupacion.objects.filter(mesa=self.mesa1).count(), 1)
        self.assertEqual(self.operar(cajero, "revisar", {"pedido": pedido})["total_clp"], 11500)

    def test_preparaciones_distintas_conservan_el_precio_y_llegan_a_cocina(self):
        cajero, mesero, admin, chef = (self.cliente(rol) for rol in ("cajero", "mesero", "admin", "chef"))
        _, caja = self.abrir(cajero)
        grupos = [{"cantidad": 1, "observacion": "Con cebolla"}, {"cantidad": 1, "observacion": "Sin cebolla"}]
        pedido = self.pedido(lineas=[{"oferta": self.plato.pk, "cantidad": 2, "preparaciones": grupos}])
        borrador = self.operar(mesero, "borrador", {"pedido": pedido})
        pedido["id"] = borrador["id"]
        recuperado = self.estado(cajero, "venta").json()["borradores"][0]["pedido"]["lineas"][0]
        self.assertEqual(recuperado["preparaciones"], grupos)
        # Una autorización sigue correspondiendo al total de unidades de la oferta.
        solicitud = self.operar(mesero, "precio", {"pedido": pedido, "oferta": self.plato.pk,
                                 "cantidad": 2, "precio": 4000, "motivo": "Convenio de práctica"})
        self.operar(admin, "resolver", {"id": solicitud["solicitud"], "aprobar": True, "motivo": "Autorizado"})
        pedido["lineas"][0]["autorizacion"] = solicitud["solicitud"]
        datos = self.solicitud_confirmar(cajero, caja, pedido)
        grupos[0]["observacion"] = "Con mostaza"
        self.operar(cajero, "confirmar", datos, estado=409)
        grupos[0]["observacion"] = "Con cebolla"
        venta = self.operar(cajero, "confirmar", datos)
        self.assertEqual(venta["total_clp"], 8000)
        self.assertEqual(self.operar(cajero, "confirmar", datos), venta)
        comanda = self.estado(chef, "cocina").json()["pedidos"][0]["lineas"]
        self.assertEqual([(l["cantidad"], l["nota"]) for l in comanda], [(1, "Con cebolla"), (1, "Sin cebolla")])
        self.assertEqual(self.estado(cajero, "entregas").json()["pedidos"][0]["lineas"][0]["preparaciones"], grupos)
        self.assertEqual(db.Linea.objects.filter(pedido_id=venta["pedido_id"]).count(), 1)

    def test_consumo_anulacion_y_reportes(self):
        cajero, admin = self.cliente("cajero"), self.cliente("admin")
        _, caja = self.abrir(cajero)
        consumo = self.pedido(operacion="interno", trabajador=self.trabajador.pk)
        self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, consumo))
        self.assertEqual(db.Cobro.objects.count(), 0)
        venta = self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, self.pedido()))
        anulacion = self.operar(cajero, "solicitar-anulacion", {"pedido": venta["pedido_id"], "motivo": "Duplicado"})
        decision = {"id": anulacion["id"], "aprobar": True, "motivo": "Verificado en caja"}
        self.operar(admin, "resolver", decision)
        self.operar(admin, "resolver", decision, estado=409)
        self.assertEqual(db.Movimiento.objects.filter(clase="reverso").count(), 1)
        resumen = self.estado(cajero, "caja").json()["cajas"][0]
        self.assertEqual((resumen["esperado"], resumen["interno"]), (10000, 11500))
        fecha = timezone.localdate().isoformat()
        informe = self.operar(admin, "reportar", {"inicio": fecha, "fin": fecha})
        self.assertEqual((informe["ventas_anuladas"], informe["ventas_clp"], informe["consumo_clp"]), (1, 0, 11500))

    def test_reporte_detalla_productos_de_todos_los_trabajadores(self):
        cajero, admin = (self.cliente(rol) for rol in ("cajero", "admin"))
        _, caja = self.abrir(cajero)
        trabajadores = [self.trabajador] + [
            db.Trabajador.objects.create(nombre=f"Trabajador {n}", codigo=f"T{n}") for n in range(2, 27)
        ]
        for trabajador in trabajadores:
            pedido = self.pedido(operacion="interno", trabajador=trabajador.pk)
            self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, pedido))
        pedido = self.pedido(operacion="interno", trabajador=self.trabajador.pk)
        self.operar(cajero, "confirmar", self.solicitud_confirmar(cajero, caja, pedido))
        fecha = timezone.localdate()
        informe = self.operar(admin, "reportar", {"inicio": fecha.isoformat(), "fin": fecha.isoformat()})
        self.assertEqual(len(informe["trabajadores"]), 26)
        self.assertEqual(informe["trabajadores"][0]["cantidad"], 23000)
        productos = informe["trabajadores"][0]["productos"]
        self.assertEqual([(p["nombre"], p["cantidad"], p["importe_clp"]) for p in productos],
                         [("Bebida", 2, 3000), ("Hamburguesa", 4, 20000)])
        self.assertEqual(db.Cobro.objects.count(), 0)
        anterior = (fecha - timedelta(days=1)).isoformat()
        vacio = self.operar(admin, "reportar", {"inicio": anterior, "fin": anterior})
        self.assertEqual(vacio["trabajadores"], [])

    def test_administracion_sin_asignacion_masiva_y_perfil(self):
        admin, cajero = self.cliente("admin"), self.cliente("cajero")
        creado = self.operar(admin, "guardar-registro", {"recurso": "usuario", "campos": {
            "cuenta": "barra", "nombre": "Barra", "rol": "cajero", "puntos": [self.punto.pk],
            "is_superuser": True, "password": "ignorar"}})
        nuevo = db.Usuario.objects.get(pk=creado["id"])
        self.assertFalse(nuevo.is_superuser)
        self.assertFalse(nuevo.has_usable_password())
        self.operar(admin, "anular-registro", {"recurso": "usuario", "id": nuevo.pk, "motivo": "Baja"})
        nuevo.refresh_from_db()
        self.assertFalse(nuevo.is_active)
        self.operar(cajero, "perfil", {"nombre": "Cajera Nueva", "rol": "admin"})
        usuario = db.Usuario.objects.get(pk=self.cuentas["cajero"].pk)
        self.assertEqual((usuario.nombre, usuario.rol), ("Cajera Nueva", "cajero"))


@override_settings(PASSWORD_HASHERS=HASHERS_PRUEBA)
class ConcurrenciaPostgreSQL(TransactionTestCase):
    """Valida bloqueos reales usando conexiones independientes."""

    def setUp(self):
        from django.db import connection
        if connection.vendor != "postgresql":
            self.skipTest("Requiere PostgreSQL para verificar bloqueos de filas.")
        from negocio import cajas
        from negocio.identidad import actor_de

        self.punto = db.Punto.objects.create(nombre="Caja de concurrencia", mesas=True)
        self.actor = db.Usuario.objects.create_user(username="cajero", password=CLAVE_PRUEBA, rol="cajero")
        self.actor.puntos.add(self.punto)
        self.actor = actor_de(self.actor)
        jornada = cajas.abrir_jornada(self.actor, timezone.localdate())
        self.caja = cajas.abrir_caja(self.actor, self.punto.pk, jornada.id, 10000)
        self.oferta = db.Oferta.objects.create(punto=self.punto, precio=1000,
            producto=db.Producto.objects.create(nombre="Snack", tipo="terminado"))

    def simultaneo(self, ejecutar):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import close_old_connections, connections
        from negocio.errores import Conflicto

        inicio = Barrier(2, timeout=5)

        def trabajador():
            close_old_connections()
            try:
                inicio.wait()
                return ejecutar()
            except Conflicto:
                return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as ejecutor:
            trabajos = [ejecutor.submit(trabajador) for _ in range(2)]
            return [trabajo.result(timeout=12) for trabajo in trabajos]

    @override_settings(TERMINAL_DEMO=True)
    def test_apertura_demo_concurrente_crea_una_sola_jornada_vigente(self):
        from negocio import cajas

        cajas.cerrar_caja(self.actor, self.caja.id, 10000)
        cajas.cerrar_jornada(self.actor, db.Jornada.objects.get(abierta=True).pk)
        resultados = self.simultaneo(lambda: cajas.abrir_jornada(self.actor, timezone.localdate()))
        self.assertTrue(all(resultados))
        self.assertEqual(resultados[0].id, resultados[1].id)
        self.assertEqual(db.Jornada.objects.count(), 2)
        self.assertEqual(db.Jornada.objects.filter(abierta=True).count(), 1)

    def test_confirmar_misma_clave_en_dos_conexiones(self):
        from negocio.contratos import LineaEntrada, PagoDeclarado, PedidoEntrada
        from negocio.pedidos import confirmar_pedido

        pedido = PedidoEntrada(self.punto.pk, "retiro", "venta", (LineaEntrada(self.oferta.pk, 1),))
        clave = str(uuid4())
        primero, segundo = self.simultaneo(lambda: confirmar_pedido(
            self.actor, self.caja.id, pedido, PagoDeclarado("tarjeta"), clave))
        self.assertEqual(primero, segundo)
        self.assertEqual(db.Cobro.objects.count(), 1)
        self.assertEqual(db.Movimiento.objects.count(), 1)

    def test_dos_cajas_intentan_cobrar_el_mismo_codigo(self):
        from queue import Queue
        from negocio import cajas, fila
        from negocio.contratos import LineaEntrada, PagoDeclarado, PedidoEntrada
        from negocio.identidad import actor_de
        from negocio.pedidos import confirmar_pedido

        otro = db.Usuario.objects.create_user(username="otra_caja", password=CLAVE_PRUEBA, rol="cajero")
        otro.puntos.add(self.punto)
        actor = actor_de(otro)
        caja = cajas.abrir_caja(actor, self.punto.pk, db.Jornada.objects.get().pk, 10000)
        operadores = Queue()
        operadores.put((self.actor, self.caja.id))
        operadores.put((actor, caja.id))
        registro = fila.crear(self.punto.pk, {"solicitud": str(uuid4()), "grupos": [
            {"oferta": self.oferta.pk, "cantidad": 1, "opciones": []}]}, "local")
        pedido = PedidoEntrada(self.punto.pk, "retiro", "venta", (LineaEntrada(self.oferta.pk, 1),),
                               fila=str(registro.solicitud))

        def cobrar():
            usuario, numero = operadores.get_nowait()
            return confirmar_pedido(usuario, numero, pedido, PagoDeclarado("tarjeta"), str(uuid4()))

        resultados = self.simultaneo(cobrar)
        self.assertEqual(sum(r is not None for r in resultados), 1)
        self.assertEqual(db.Cobro.objects.count(), 1)
        self.assertEqual(db.PedidoFila.objects.get().venta_id, db.Pedido.objects.get().pk)

    def test_entrega_final_en_dos_conexiones(self):
        from negocio.atencion import registrar_entrega
        from negocio.contratos import LineaEntrada, PagoDeclarado, PedidoEntrada
        from negocio.pedidos import confirmar_pedido

        pedido = PedidoEntrada(self.punto.pk, "retiro", "venta", (LineaEntrada(self.oferta.pk, 1),))
        confirmar_pedido(self.actor, self.caja.id, pedido, PagoDeclarado("tarjeta"), str(uuid4()))
        linea = db.Linea.objects.get()
        resultados = self.simultaneo(lambda: registrar_entrega(self.actor, linea.pk, 1))
        self.assertEqual(sum(r is not None for r in resultados), 1)
        linea.refresh_from_db()
        self.assertEqual(linea.entregado, 1)
        self.assertEqual(db.Entrega.objects.count(), 1)
