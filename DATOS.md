# PostgreSQL y diccionario de datos

Las migraciones de [negocio](negocio/migrations/) son la fuente ejecutable del esquema. [esquema-postgresql.sql](esquema-postgresql.sql) contiene la instantánea estructural generada desde su estado con el compilador PostgreSQL de Django. Las comprobaciones iniciales en PGlite y PostgreSQL de Docker figuran en [validacion](validacion/). La migración 0002 añade las preparaciones por línea a las bases existentes y conserva las observaciones históricas. Desde `safari-pos`, con el PostgreSQL local en ejecución:

```bash
python manage.py migrate --plan
python manage.py migrate
```

`migrate` instala y registra también las dependencias de autenticación, tipos de contenido y sesiones. `sembrar_safari` crea los datos ficticios en localhost.

```mermaid
erDiagram
    PUNTO ||--o{ OFERTA : publica
    PRODUCTO ||--o{ OFERTA : integra
    PUNTO }o--o{ USUARIO : asigna
    JORNADA ||--o{ CAJA : agrupa
    USUARIO ||--o{ CAJA : abre
    PUNTO ||--o{ CAJA : alberga
    PUNTO ||--o{ PEDIDO : recibe
    CAJA o|--o{ PEDIDO : confirma
    TRABAJADOR o|--o{ PEDIDO : consume
    PEDIDO ||--|{ LINEA : contiene
    OFERTA ||--o{ LINEA : referencia
    PEDIDO ||--o| COBRO : origina
    PEDIDO ||--o{ TICKET : emite
    PEDIDO ||--o{ SOLICITUD : autoriza
    LINEA ||--o{ ENTREGA : registra
    PUNTO ||--o{ MESA : dispone
    MESA ||--o{ OCUPACION : registra
    PEDIDO ||--o{ OCUPACION : utiliza
    COBRO ||--o{ MOVIMIENTO : concilia
    USUARIO ||--o{ AUDITORIA : origina
```

| Entidad | Campos y restricciones |
|---|---|
| Punto | Nombre único sin distinguir mayúsculas, activo y uso de mesas |
| Usuario | Cuenta, rol, nombre, hash de Django, vinculación con puntos, versión de sesión y TOTP cifrado |
| Límite de acceso | Identificador seudónimo derivado, ventana, número de fallos y bloqueo temporal |
| Producto | Nombre, tipo, imagen de catálogo y estado |
| Oferta | Punto, producto y precio en CLP. Combinación punto–producto única |
| Trabajador | Código interno único, nombre y estado |
| Jornada | Fecha de Chile única, apertura y cierre. Única jornada abierta |
| Caja | Jornada, punto, cajero, fondo, estado, arqueo, motivo de diferencia. Una caja abierta por cajero |
| Pedido | Punto, actor, caja y trabajador cuando corresponda, modalidad, estado, total, confirmación, UUID de idempotencia y huella |
| Línea | Oferta, producto, nombre y tipo históricos, cantidad, observación, grupos de preparación, precio original y aplicado, saldo entregado |
| Solicitud | Clase, estado, pedido, actores, motivo y decisión. Precio especial ligado a oferta, producto, cantidad y precio original |
| Cobro | Un registro por pedido de venta. Medio declarado e importe. Efectivo recibido cuando corresponde |
| Movimiento | Venta o reverso vinculado a caja y cobro. Un reverso por movimiento original |
| Mesa y ocupación | Código único por punto. La reactivación conserva el código y el historial de ocupaciones. Una ocupación activa por mesa y pedido |
| Ticket | Folio único, destino y documento JSONB versionado; un ticket por destino y pedido |
| Entrega | Línea, cantidad positiva, actor y fecha |
| Auditoría | Evento, actor, entidad, identificador, fecha y detalle JSONB versionado |

Los importes se mantienen en CLP enteros. La confirmación bloquea la caja, vuelve a calcular el pedido y registra cobro, movimiento, folios y auditoría de forma atómica. Cocina recibe la proyección de su comanda sin precios. La anulación por administrador se habilita mientras la caja original esté abierta, porque el reverso se asocia a su arqueo. El tratamiento de anulaciones posteriores al cierre requiere una definición adicional del parque.

El criterio 3.1.2 pide una base no relacional en la nube. JSONB se usa para documentos flexibles dentro de PostgreSQL. La fase 2 mantiene la arquitectura aprobada con un motor y deja pendiente acordar con el docente la evidencia exigida para ese criterio. Si exige un segundo motor, el Informe 2 y la fase 0 identifican la proyección de tickets como una opción que debe aprobarse antes de incorporar esa tecnología.

### Pedidos anticipados por punto

`negocio_pedidofila` guarda la selección temporal del visitante. El campo `punto_id` referencia al punto de atención. `solicitud` identifica reintentos del mismo envío y `codigo` conserva los seis dígitos, incluidos ceros iniciales. Ambos son únicos. `lineas` contiene cantidades, preparaciones y valores de catálogo calculados en el servidor. El límite del menú es 50 unidades. `origen` es una huella del origen de red para moderar el ritmo de creación de códigos. Existen índices para el vencimiento y para origen con vencimiento.

El código permanece vigente 90 minutos. Solo un cajero autorizado en ese punto puede cargarlo. Las ventas de fila permiten ajustar el carrito y elegir modalidad. El precio especial, el borrador y el consumo interno siguen en el flujo manual. `venta_id` queda vacío hasta que el cobro se confirma en la misma transacción que la venta. El bloqueo de la fila impide vincularla a dos cobros. Al generar nuevos códigos se eliminan las selecciones que llevan más de un día vencidas. La venta, los movimientos y la auditoría se conservan.
