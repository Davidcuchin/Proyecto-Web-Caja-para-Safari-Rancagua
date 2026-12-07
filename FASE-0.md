# Fase 0 · Revisión de fuentes

Se revisaron las 30 páginas del Informe Final 2, las 8 páginas del instructivo y su rúbrica, las 5 páginas de la plantilla y el traspaso visual con sus tres resoluciones.

## Arquitectura que se conserva

Aplicación modular Django 5.2 con HTML, CSS y JavaScript sin un frontend separado. En la vista lógica, el pedido enlaza oferta, caja, cobro o consumo interno, ocupación, tickets y entregas. En la vista de desarrollo, las plantillas y recursos web quedan separados de los contratos de negocio, el ORM y los datos. En procesos, cajero o mesero preparan el pedido, el cajero confirma, cocina prepara y el cajero registra lo entregado. En despliegue, navegador por HTTPS → Django en Vercel → PostgreSQL en Neon por TLS, con código en GitHub privado. Los escenarios de los cuatro perfiles comprueban la coherencia entre vistas.

La confirmación futura es atómica e idempotente. Precios históricos, dinero en CLP entero, caja propia, permisos por punto y objeto, instantáneas de tickets y anulación con auditoría son decisiones del diseño. La fase 1 sirve la interfaz con Django y prepara PostgreSQL 17 mediante Compose. El frontend funciona de forma independiente de la base.

## Pantallas

El mapa por perfil, rutas, módulos y responsabilidades está en [MAPA.md](MAPA.md).

## Trazabilidad

| Criterio de la rúbrica | Archivo o sección prevista | Fase | Evidencia |
|---|---|---|---|
| 3.1.1.1 Función y procesos | `web/`, informe § III.1 | 1 y 2 | Recorridos, pantallas por perfil y validación del flujo integrado |
| 3.1.1.2 Estética y funciones | `web/static/safari/css/` y figuras | 1 | Capturas en resoluciones del diseño, estado y controles táctiles |
| 3.1.2.3 Estructura de datos | Informe § III.2, futuro modelo/diagrama, SQL y diccionario | 2 | Restricciones, índices y trazabilidad al MER, decisión sobre datos no relacionales |
| 3.1.2.4 Optimización y normalización | Informe § III.2 y futuros modelos/migraciones | 2 | Relaciones normalizadas, justificación de índices y mediciones |
| 3.1.3.5 Patrones de seguridad | `negocio/`, informe § III.3–4 | 1 (contratos), 2 (controles) | Matriz de roles y puntos, revisión defensiva de código y pruebas de permisos/integridad |
| 3.1.3.6 Colaboración | Informe § III.4 y futuro historial Git | Cierre | Contribuciones y revisiones efectivamente registradas |
| 3.1.4.7 Entorno | `README.md`, `requirements.txt`, `compose.yaml` | 1 local, 2 y cierre | Ejecución local, salud de PostgreSQL e integración en Preview cuando proceda |
| 3.1.4.8 Documentación de implementación | `README.md`, informe § III.6 | 1 y cierre | Comandos reproducibles y capturas de la configuración ejecutada |
| 3.1.5.9 Cobertura | Informe § III.5 y plan P01–P16 de la Evaluación 2 | 1 UI, 2 resto | Casos críticos, bordes, integración, carga y aceptación |
| 3.1.5.10 Ejecución | `VALIDACION.md`, informe § III.5 | 1 UI, 2 y cierre | Procedimiento, ambiente, esperado, obtenido y archivo de evidencia |
| 3.1.5.11 Validación de resultados | `VALIDACION.md`, informe § III.5 | 1 UI, 2 y cierre | Resultados contrastados y registro de incidencias |
| 3.1.6.12 Comparación | Informe § III.5 | 1 UI, 2 y cierre | Diferencias entre salida esperada y observada, con causa cuando se verifique |
| 3.1.6.13 Recomendaciones | Informe § III.5 y IV | 1 UI, cierre | Correcciones verificadas y recomendaciones derivadas de los resultados |
| 3.1.6.14 Preguntas del profesor | `MAPA.md`, defensa final | Cierre | Explicación de reglas, decisiones y evidencias comprobadas |
| 3.1.6.15 Informe | `informe-evaluacion-3/informe.tex` | 1 estructura, cierre | Portada, índice, introducción, objetivo, desarrollo, conclusiones y referencias |

## Diferencias y decisiones pendientes

- **Identidad visual.** El informe anterior muestra navegación centrada y rojo `#AE0C14`. La guía aprobada fija el dock verde flotante y rojo `#AE0C15`. Se aplica el diseño más reciente a la presentación.
- **Base no relacional.** El criterio 3.1.2 exige base relacional y no relacional en la nube. Las columnas JSONB del diseño son documentos en PostgreSQL. Antes de construir persistencia, validar con el docente si acepta el alcance documentado. Si exige un segundo motor, acordar un caso acotado y verificable, por ejemplo una proyección secundaria de tickets versionados, manteniendo las operaciones e importes autoritativos en PostgreSQL. Evaluar consistencia, acceso, retención, diagrama, diccionario y evidencia específica del segundo sistema.
- **Perfil y comprobantes.** La matriz del informe concede edición propia y copia autorizada al administrador. Se añaden Perfil y consulta desde Administración para ese rol. La copia por mesero sigue pendiente y su interfaz carece del control. Cocina sólo ve preparación.
- **Operación y anulaciones.** El cierre de jornada se representa según la decisión provisional del informe, por cajero con todas las cajas cerradas. La autoridad final y el reverso monetario quedan por acordar. La interfaz incluye solicitud y decisión de anulación, con el efecto financiero reservado para la fase 2.
- **Unicidad de mesa.** El texto funcional pide código único, mientras que el diagrama indica unicidad por punto. El formulario usa el criterio del modelo relacional, con A1–H7 y unicidad por punto.
- **Persistencia e infraestructura.** Docker Compose prepara la base local. Faltan conexión ORM, migraciones, credenciales de producción, despliegue, restauración y verificación en Preview. Se mantienen las decisiones pendientes sobre retención, recuperación, permisos y documentos tributarios del Informe 2.
- **Evidencia.** Las observaciones EV7, EV9, EV14, EV18 y EV21 provienen del caso citado en el Informe 2. La prueba con trabajadores y la colaboración requieren evidencia de su ejecución.
