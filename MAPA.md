# Mapa de pantallas y módulos

## Pantallas

| Pantalla | Ubicación | Perfiles | Finalidad |
|---|---|---|---|
| Acceso | `/acceso/` · `web/templates/web/acceso.html` | Todos | Inicio de sesión via Django con segundo factor según el entorno y la cuenta |
| Nueva venta | `/#venta` · `screens/venta.js` | Cajero, mesero | Buscar, filtrar, componer el pedido, pedir precio especial y guardar o retomar borradores |
| Modalidad y operación | Diálogo de Venta · `screens/venta.js` | Cajero, mesero | Seleccionar retiro o mesa, y venta o consumo interno. Indicar mesa o trabajador si corresponde |
| Revisar operación | Diálogo de Venta · `screens/venta.js` | Cajero | Revisar el total, elegir el medio de pago, ingresar el efectivo con el teclado y comprobar el vuelto |
| Jornada y caja | `/#caja` · `screens/caja.js` | Cajero | Abrir jornada/caja propia y revisar fondo y arqueo |
| Mesas | `/#mesas` · `screens/atencion.js` | Cajero, mesero | Consultar ocupación, trasladar y liberar manualmente |
| Cocina | `/#cocina` · `screens/atencion.js` | Chef | Ver elaborados, cantidades y observaciones y marcar preparación |
| Barra y entregas | `/#entregas` · `screens/atencion.js` | Cajero | Registrar entregas parciales, revisar saldo, consultar/copiar comprobante, solicitar anulación |
| Administración | `/#administracion` · `screens/admin.js` | Administrador | Mantener seis catálogos y consultar/copiar comprobantes |
| Autorizaciones | `/#autorizaciones` · `screens/admin.js` | Administrador | Revisar y decidir precios especiales y solicitudes de anulación |
| Reportes | `/#reportes` · `screens/gestion.js` | Administrador | Filtrar período y punto, revisar ventas, consumos, entregas y rankings |
| Perfil | `/#perfil` · `screens/gestion.js` | Todos | Consultar la cuenta y cerrar sesión. Cajero, mesero y administrador pueden editar su nombre |

Django exige una sesión vigente y verifica las operaciones por rol, punto y objeto. El selector cambia el punto de trabajo dentro del alcance de la cuenta activa.

## Presentación

| Archivo | Responsabilidad |
|---|---|
| [safari/settings.py](safari/settings.py), [safari/urls.py](safari/urls.py), [web/views.py](web/views.py) | Entorno local, rutas y renderizado Django |
| [web/templates/web/](web/templates/web/) | Marco HTML compartido, cabecera, acceso y contenedor de operación |
| [web/static/safari/css/](web/static/safari/css/) | Estilos de base, navegación y pantallas, y diseño de venta |
| [dominio.js](web/static/safari/js/dominio.js) | Etiquetas de operación, destino y fecha chilena |
| [estado.js](web/static/safari/js/estado.js), [api.js](web/static/safari/js/api.js) | Carritos abiertos en memoria, proyecciones, peticiones autenticadas y CSRF |
| [main.js](web/static/safari/js/main.js) y [ui.js](web/static/safari/js/ui.js) | Navegación por perfil, formato CLP, diálogos, estados, tablas y foco |
| [screens/](web/static/safari/js/screens/) | Componentes y controles por área funcional |

## Servicios de negocio

[contratos.py](negocio/contratos.py) describe entradas y salidas tipadas. Las rutas de [web/api.py](web/api.py) convierten datos JSON en contratos tipados. Las proyecciones de [web/proyecciones.py](web/proyecciones.py) limitan los datos enviados según la pantalla.

| Módulo | Funciones | Propósito |
|---|---|---|
| [identidad.py](negocio/identidad.py) | `iniciar_sesion`, `cerrar_sesion`, `exigir_permiso`, `actualizar_nombre` | Establecer la identidad y proteger el alcance de acceso |
| [catalogo.py](negocio/catalogo.py) | `listar_puntos`, `listar_ofertas` | Resolver contexto, ofertas y precios vigentes |
| [cajas.py](negocio/cajas.py) | `abrir_jornada`, `obtener_caja`, `abrir_caja`, `cerrar_caja`, `cerrar_jornada` | Operar jornada, caja y arqueo |
| [pedidos.py](negocio/pedidos.py) | `listar_borradores`, `guardar_borrador`, `revisar_pedido`, `confirmar_pedido` | Preparar, verificar y registrar operaciones |
| [autorizaciones.py](negocio/autorizaciones.py) | `solicitar_precio`, `solicitar_anulacion`, `listar_solicitudes`, `resolver_solicitud` | Vincular decisiones a una línea o a un pedido |
| [mesas.py](negocio/mesas.py) | `listar_mesas`, `asignar_mesa`, `trasladar_mesa`, `liberar_mesa` | Gestionar ocupaciones vigentes e historial |
| [atencion.py](negocio/atencion.py) | `marcar_preparado`, `listar_entregas`, `registrar_entrega` | Coordinar la preparación y el registro de cantidades |
| [tickets.py](negocio/tickets.py) | `generar_tickets`, `consultar_tickets`, `copiar_comprobante` | Mantener los documentos por folio y destino |
| [administracion.py](negocio/administracion.py) | `listar_registros`, `guardar_registro`, `anular_registro` | Administrar recursos con listas autorizadas de campos |
| [reportes.py](negocio/reportes.py) | `resumir_periodo` | Consolidar importes, muestras, tiempos y rankings |
| [auditoria.py](negocio/auditoria.py) | `registrar_evento` | Registrar eventos internos sujetos a permisos y a la transacción |

## Recorridos de integración

1. **Confirmar venta.** Venta envía una revisión al servidor. Tras elegir medio de pago, reenvía el pedido con el identificador de caja, la firma del precio revisado y un UUID. Si hay un error de conexión, la interfaz reintenta la misma solicitud. `confirmar_pedido` devuelve los folios persistidos.
2. **Entregar a una mesa.** Entregas envía el ID de línea y la cantidad. `registrar_entrega` comprueba saldo, punto y estado y registra actor e instante. Mesas permite liberar manualmente una mesa de un pedido confirmado con entrega completa.
