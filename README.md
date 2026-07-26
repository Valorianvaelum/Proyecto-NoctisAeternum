# Noctis Aeternum

Noctis Aeternum es un sistema de gestión comercial y operativa para una tienda física de tecnología y servicio técnico. Centraliza clientes, empleados y roles, productos e insumos, inventario y trazabilidad, caja, ventas directas, pagos, facturación interna, presupuestos, solicitudes de servicio, órdenes de trabajo, proveedores, reservas físicas, reservas de tienda online, preventas, señas y conversión de reservas en ventas.

El comprobante emitido por la aplicación es interno. El sistema no debe considerarse un sistema fiscal homologado ni una integración de facturación electrónica.

## Estado del proyecto

- Ejecución local mediante Docker Compose.
- Backend en Django 5.0.6.
- Base de datos MySQL.
- Migraciones disponibles desde `0001` hasta `0014`.
- Suite actual: 87 pruebas, todas aprobadas en el checkpoint funcional.
- Acceso local: `http://localhost:5176`.
- La capa visual actual es funcional y puede revisarse posteriormente como una etapa independiente.

No existe un despliegue productivo confirmado.

## Requisitos

- Docker Desktop o Docker Engine con Docker Compose.
- Git para clonar y versionar el repositorio.
- Un navegador web.
- Un archivo `.env` local basado en `.env.example`.

Docker proporciona Python, Django y MySQL; no es necesario instalarlos localmente para usar el entorno recomendado.

## Configuración del entorno

Desde la raíz del repositorio, crear el archivo local de variables:

```powershell
Copy-Item .env.example .env
```

Completar en `.env` los valores requeridos:

- `DB_NAME`
- `DB_USER`
- `DB_PASSWORD`
- `DB_ROOT_PASSWORD`
- `DB_HOST`
- `DB_PORT`
- `SECRET_KEY`
- `DJANGO_ENV`
- `DJANGO_ALLOWED_HOSTS`
- `NOCTIS_SEED_PASSWORD`, sólo cuando se utilizarán los datos demo

Reglas de seguridad:

- No versionar `.env`.
- Utilizar una `SECRET_KEY` propia y no predecible.
- No reutilizar contraseñas reales en el entorno local.
- Rotar cualquier credencial que pudiera haberse expuesto anteriormente.
- No copiar secretos en comandos, documentación, capturas o registros.

## Levantar el sistema con Docker

Ubicarse en la raíz del repositorio y ejecutar:

```powershell
docker compose up -d
docker compose ps
```

La aplicación queda disponible en:

```text
http://localhost:5176
```

Para revisar registros:

```powershell
docker compose logs -f web
docker compose logs -f db
```

Para detener los servicios sin eliminar los datos persistidos:

```powershell
docker compose down
```

No ejecutar `docker compose down -v` salvo que se quiera eliminar deliberadamente el volumen y la base de datos local.

## Migraciones

Revisar el estado:

```powershell
docker compose exec web python manage.py showmigrations NoctisApp
```

Aplicar migraciones:

```powershell
docker compose exec web python manage.py migrate
```

Comprobar que los modelos no requieran migraciones nuevas:

```powershell
docker compose exec web python manage.py makemigrations --check --dry-run
```

Las migraciones existentes llegan hasta `0014`. No deben modificarse migraciones ya aplicadas; cualquier cambio de esquema debe incorporarse mediante una migración nueva y revisada.

## Datos para pruebas manuales

El comando disponible es:

```powershell
docker compose exec web python manage.py seed_manual_testing
```

Antes de ejecutarlo, definir `NOCTIS_SEED_PASSWORD` en el archivo `.env` local. Para actualizar también la contraseña de usuarios demo que ya existen:

```powershell
docker compose exec web python manage.py seed_manual_testing --reset-password
```

El comando:

- es idempotente y crea o actualiza datos determinísticos sin borrar los existentes;
- crea perfiles demo para los roles Administrador, Ventas y Técnico, además de un perfil inactivo de Soporte;
- incorpora clientes, dispositivos, proveedores, productos, insumos, servicios y una caja de pruebas;
- ejecuta la carga dentro de una transacción;
- no imprime la contraseña ni la almacena en texto plano.

Debe utilizarse exclusivamente para pruebas manuales y nunca en producción.

## Módulos funcionales

La aplicación incorpora:

- panel principal y panel administrativo;
- clientes y dispositivos;
- empleados, usuarios y roles;
- productos, proveedores e insumos;
- inventario de productos e insumos;
- solicitudes de servicio y órdenes de trabajo;
- servicios y presupuestos;
- venta directa;
- facturas internas y pagos;
- cajas, movimientos y cierres;
- reservas, señas y conversión en ventas;
- reportes y estado interno del sistema.

## Venta directa

Venta directa permite:

- seleccionar un cliente registrado o crear uno dentro de la operación;
- incluir varios productos y cantidades;
- calcular subtotal, IVA del 21 % y total;
- cobrar el total con efectivo, transferencia, tarjeta de débito o tarjeta de crédito;
- registrar, cuando corresponde, banco o entidad, marca, cuotas, recargo y referencia;
- generar la factura y el comprobante interno;
- conservar snapshots del cliente y de los productos facturados;
- descontar stock una sola vez y crear un único movimiento por producto vendido;
- ejecutar factura, pago e inventario como una operación transaccional.

La venta directa exige pago completo. Tarjeta y transferencia quedan registradas, pero no incrementan el efectivo físico de caja.

En pagos con tarjeta se distinguen:

- **total base de la factura:** importe comercial facturado;
- **recargo financiero:** costo adicional calculado para la operación con tarjeta de crédito;
- **total cobrado:** total base más el recargo financiero.

El tratamiento fiscal definitivo del recargo financiero no está definido y requiere una evaluación contable o una futura integración fiscal.

### Pagos mixtos

No está implementado en Venta directa el pago mixto arbitrario de una misma operación mediante varios medios simultáneos, por ejemplo, una parte en efectivo, otra por transferencia y otra con tarjeta.

### Pagos incompletos y saldo pendiente

Quedan fuera del alcance operativo actual:

- abonar sólo una parte del total;
- mantener una deuda posterior o cuenta corriente;
- condicionar la entrega a completar el pago;
- ofrecer financiación interna del comercio;
- gestionar cobranzas posteriores.

Existe infraestructura interna compatible con más de un pago y estados parciales de factura, pero ese comportamiento no se ofrece ni está validado como flujo operativo de Venta directa. Podrá evaluarse por separado si se define un alcance futuro.

## Reservas

Reservas es un módulo independiente conectado con Venta directa.

Orígenes admitidos:

- producto físico;
- tienda online;
- preventa.

Estados posibles:

- pendiente;
- confirmada;
- cancelada;
- vencida;
- convertida.

Reglas principales:

- Una reserva de producto físico compromete disponibilidad, pero no descuenta el stock físico.
- Una reserva de tienda online o preventa puede registrarse sin producto físico recibido.
- El producto recibido puede asociarse posteriormente desde el detalle de la reserva.
- La asociación no descuenta ni compromete stock.
- La conversión exige que el producto esté activo y tenga disponibilidad suficiente.
- Cada reserva puede generar como máximo una factura.
- La conversión es idempotente: un reintento no duplica factura, pagos, caja, stock ni movimientos.
- El stock físico se descuenta una sola vez al convertir la reserva.
- Cancelar o vencer una reserva física libera la disponibilidad comprometida.
- Reservar, cancelar o vencer no crea movimientos artificiales de inventario.

## Señas

Una reserva puede no tener seña o registrar una seña en:

- efectivo;
- transferencia;
- tarjeta con datos operativos estructurados.

Reglas principales:

- La seña no crea una factura por sí sola.
- Una seña en efectivo genera un ingreso de caja.
- Una seña por transferencia o tarjeta no modifica el efectivo físico.
- Al convertir la reserva, la seña se imputa a la factura y sólo se cobra nuevamente el saldo restante.
- La imputación es única y no duplica pagos ni caja.
- No se almacenan datos sensibles completos de tarjeta.

Resoluciones disponibles:

- pendiente;
- devuelta;
- retenida;
- aplicada;
- sin seña, cuando corresponda.

Una devolución en efectivo genera un egreso de caja. Una devolución por transferencia o tarjeta se registra administrativamente, pero la devolución monetaria debe ejecutarse por el canal externo correspondiente. Una seña aplicada a una factura no puede resolverse nuevamente desde Reservas.

El vencimiento no devuelve ni retiene automáticamente la seña: conserva la resolución pendiente para una decisión operativa posterior.

Para marcar como vencidas las reservas activas cuya fecha límite ya pasó:

```powershell
docker compose exec web python manage.py vencer_reservas
```

Este comando no se agenda por sí mismo. Debe programarse externamente mediante Task Scheduler, cron o un mecanismo equivalente.

## Caja

- Sólo el efectivo modifica el saldo físico de caja.
- Tarjeta y transferencia se registran sin incrementar el efectivo.
- Las señas en efectivo generan ingresos.
- Las devoluciones de señas en efectivo generan egresos.
- Los cierres conservan el saldo registrado y no crean ajustes artificiales.
- Pagos, señas, devoluciones, anulaciones y cierres mantienen referencias de trazabilidad.
- Los pagos mixtos no están disponibles como flujo operativo de Venta directa.

## Inventario y trazabilidad

Para productos se distinguen:

- **stock físico:** unidades registradas en existencia;
- **stock comprometido:** unidades reservadas mediante reservas físicas activas;
- **stock disponible:** stock físico menos stock comprometido.

Los movimientos de producto registran tipo, cantidad, stock anterior, stock posterior, motivo, fecha, usuario y, cuando corresponde, factura. Los productos se dan de baja de forma lógica mediante su estado activo.

El stock no se edita desde el formulario general del producto. Los cambios se realizan mediante la acción específica de ajuste de stock, que valida disponibilidad y genera trazabilidad. Ventas directas y conversiones de reservas descuentan las existencias una sola vez.

## Roles y permisos

Los roles principales existentes son:

- Administrador;
- Encargado;
- Ventas;
- Técnico;
- Soporte.

Un usuario anónimo es redirigido al inicio de sesión. Un usuario autenticado sin el rol necesario recibe una respuesta 403. Las acciones sensibles validan permisos y reglas de negocio en el servidor; ocultar un botón en la interfaz no es el único control de acceso.

El README no publica contraseñas ni credenciales demo.

## Pruebas y comprobaciones

Comprobación general de Django:

```powershell
docker compose exec web python manage.py check
```

Comprobación de migraciones pendientes:

```powershell
docker compose exec web python manage.py makemigrations --check --dry-run
```

Suite de la aplicación:

```powershell
docker compose exec web python manage.py test NoctisApp.tests
```

La suite actual contiene 87 pruebas y las 87 fueron aprobadas en el checkpoint funcional. Esta cifra documenta esa validación; no implica que la suite se ejecute automáticamente al iniciar los contenedores.

Django crea y destruye una base temporal durante la suite. El usuario de base de datos usado para pruebas debe contar con esos permisos. La suite no debe apuntarse manualmente a la base activa ni ejecutarse con credenciales administrativas documentadas.

## Comandos útiles

```powershell
# Estado de los contenedores
docker compose ps

# Logs
docker compose logs -f web
docker compose logs -f db

# Migraciones
docker compose exec web python manage.py showmigrations NoctisApp
docker compose exec web python manage.py migrate
docker compose exec web python manage.py makemigrations --check --dry-run

# Datos demo
docker compose exec web python manage.py seed_manual_testing
docker compose exec web python manage.py seed_manual_testing --reset-password

# Vencimiento de reservas
docker compose exec web python manage.py vencer_reservas

# Comprobaciones y pruebas
docker compose exec web python manage.py check
docker compose exec web python manage.py test NoctisApp.tests
```

## Seguridad y limitaciones

- `.env` nunca debe versionarse.
- `SECRET_KEY` es obligatoria y debe administrarse como secreto.
- No se almacenan números completos de tarjeta, códigos de seguridad ni otros datos sensibles completos.
- Los comprobantes generados son internos y no equivalen a una factura electrónica fiscal homologada.
- No existe una integración confirmada con ARCA/AFIP.
- El tratamiento fiscal de los recargos financieros requiere definición.
- Bootstrap y Bootstrap Icons se cargan actualmente desde CDN, por lo que la interfaz depende de conectividad para esos recursos.
- La configuración actual es de desarrollo local. Un despliegue productivo requiere endurecer seguridad, servidor de aplicación, archivos estáticos, cabeceras, secretos, base de datos, copias de respaldo, monitoreo y HTTPS.
