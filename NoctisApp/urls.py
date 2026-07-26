from django.urls import path
from . import views

# ==========================
# Importaciones de vistas modulares
# ==========================
from .views.dashboard_views import DashboardView, AdminDashboardView
from .views.cliente_views import (
    ClienteListView, ClienteDetailView, ClienteCreateView,
    ClienteUpdateView, ClienteBajaView, ClienteAltaView
)
from .views.empleado_views import (
    EmpleadoListView, EmpleadoDetailView, EmpleadoCreateView,
    EmpleadoUpdateView, EmpleadoBajaView, EmpleadoAltaView, EmpleadoRegistroExitosoView
)
from .views.producto_views import (
    ProductoListView, ProductoDetailView, ProductoCreateView,
    ProductoUpdateView, ProductoDeleteView, ProductoStockView
)
from .views.servicio_views import (
    ServicioListView, ServicioDetailView, ServicioCreateView,
    ServicioUpdateView, ServicioDeleteView
)
from .views.solicitud_servicio_views import (
    SolicitudServicioListView, SolicitudServicioCreateView,
    SolicitudServicioUpdateView, SolicitudServicioDeleteView,
    generar_ot_desde_solicitud,
)
from .views.orden_trabajo_views import (
    OrdenTrabajoListView,
    OrdenTrabajoCreateView,
    OrdenTrabajoUpdateView,
    OrdenTrabajoDetailView,
    OrdenTrabajoDeleteView,
    get_dispositivos_por_cliente
)

from .views.dispositivo_views import (
    DispositivoListView, DispositivoCreateView,
    DispositivoUpdateView, DispositivoDeleteView
)
from .views.factura_views import (
    FacturaListView,
    FacturaDetailView,
    FacturaCreateView,
    FacturaUpdateView,     # ✅ debe estar aquí
    FacturaDeleteView,
    factura_pdf,
    obtener_ordenes_por_cliente,
    solicitudes_cliente,
    registrar_pago_factura,

)
from NoctisApp.views.proveedor_views import (
    ProveedorListView,
    ProveedorCreateView,
    ProveedorUpdateView,
    cambiar_estado_proveedor,
)

from .views.inventario_views import (
    InsumoListView, InsumoCreateView, InsumoUpdateView,
    InsumoDeleteView, MovimientoCreateView
)
from .views.uso_insumo_ot_views import UsoInsumoOTCreateView
from .views.caja_views import (
    MovimientoCajaListView, MovimientoCajaCreateView,
    MovimientoCajaUpdateView, MovimientoCajaDeleteView
)
from .views.presupuesto_views import (
    presupuesto_list, presupuesto_create_dinamico,
    aprobar_presupuesto
)
from .views.reporte_views import ReporteDashboardView
from .views.estado_sistema_views import estado_sistema, estado_sistema_datos
from .views.venta_views import venta_directa
from .views.reserva_views import (
    reserva_asociar_producto,
    reserva_cancelar,
    reserva_convertir,
    reserva_create,
    reserva_detail,
    reserva_list,
    reserva_resolver_sena,
)
from .views.usuario_views import RegistroUsuarioView

from .views.caja_views import (
    CajaListView,
    CajaCreateView,
    CajaDetailView,
    CajaCloseView,
    MovimientoCajaListView,
    MovimientoCajaCreateView,
    MovimientoCajaUpdateView,
    MovimientoCajaDeleteView,
    cierre_diario,
    reabrir_caja,
    CajaDeleteView
)
# ==========================
# Configuración del namespace
# ==========================
app_name = "noctis"

# ==========================
# Rutas principales
# ==========================
urlpatterns = [
    # DASHBOARD
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("admin_dashboard/", AdminDashboardView.as_view(), name="admin_dashboard"),

    # CLIENTES
# CLIENTES
path("clientes/", ClienteListView.as_view(), name="clientes_list"),
path("clientes/nuevo/", ClienteCreateView.as_view(), name="clientes_create"),
path("clientes/<int:pk>/", ClienteDetailView.as_view(), name="clientes_detail"),
path("clientes/editar/<int:pk>/", ClienteUpdateView.as_view(), name="clientes_edit"),
path("clientes/baja/<int:pk>/", ClienteBajaView.as_view(), name="clientes_baja"),
path("clientes/alta/<int:pk>/", ClienteAltaView.as_view(), name="clientes_alta"),


# ==========================
# EMPLEADOS
# ==========================
path("empleados/", EmpleadoListView.as_view(), name="empleados_list"),
path("empleados/nuevo/", EmpleadoCreateView.as_view(), name="empleados_create"),
path("empleados/<int:pk>/", EmpleadoDetailView.as_view(), name="empleados_detail"),
path("empleados/editar/<int:pk>/", EmpleadoUpdateView.as_view(), name="empleados_edit"),
path("empleados/baja/<int:pk>/", EmpleadoBajaView.as_view(), name="empleados_baja"),
path("empleados/alta/<int:pk>/", EmpleadoAltaView.as_view(), name="empleados_alta"),
path("empleados/registro-exitoso/", EmpleadoRegistroExitosoView.as_view(), name="empleado_registro_exitoso"),



# ==========================
# PRODUCTOS
# ==========================
path("productos/", ProductoListView.as_view(), name="productos_list"),
path("productos/nuevo/", ProductoCreateView.as_view(), name="productos_create"),
path("productos/<int:pk>/", ProductoDetailView.as_view(), name="productos_detail"),
path("productos/editar/<int:pk>/", ProductoUpdateView.as_view(), name="productos_update"),
path("productos/eliminar/<int:pk>/", ProductoDeleteView.as_view(), name="productos_delete"),
path("productos/<int:pk>/stock/", ProductoStockView.as_view(), name="productos_stock"),



    # SERVICIOS
    path("servicios/", ServicioListView.as_view(), name="servicios_list"),
    path("servicios/<int:pk>/", ServicioDetailView.as_view(), name="servicios_detail"),
    path("servicios/nuevo/", ServicioCreateView.as_view(), name="servicios_create"),
    path("servicios/<int:pk>/editar/", ServicioUpdateView.as_view(), name="servicios_update"),
    path("servicios/<int:pk>/eliminar/", ServicioDeleteView.as_view(), name="servicios_delete"),

    # SOLICITUDES DE SERVICIO
    path("solicitudes/", SolicitudServicioListView.as_view(), name="solicitudes_list"),
    path("solicitudes/nueva/", SolicitudServicioCreateView.as_view(), name="solicitudes_create"),
    path("solicitudes/<int:pk>/editar/", SolicitudServicioUpdateView.as_view(), name="solicitudes_update"),
    path("solicitudes/<int:pk>/eliminar/", SolicitudServicioDeleteView.as_view(), name="solicitudes_delete"),
    path("solicitudes/<int:pk>/generar-ot/", generar_ot_desde_solicitud, name="solicitudes_generar_ot"),
    # ==========================
# AJAX: obtener dispositivos por cliente
# ==========================
path('solicitudes/get_dispositivos/<int:cliente_id>/', get_dispositivos_por_cliente, name='get_dispositivos_por_cliente'),

    # ÓRDENES DE TRABAJO
 # ==========================
# ÓRDENES DE TRABAJO
# ==========================
path("ordenes/", OrdenTrabajoListView.as_view(), name="ordenes_list"),
path("ordenes/<int:pk>/", OrdenTrabajoDetailView.as_view(), name="ordenes_detail"),
path("ordenes/nueva/", OrdenTrabajoCreateView.as_view(), name="ordenes_create"),
path("ordenes/editar/<int:pk>/", OrdenTrabajoUpdateView.as_view(), name="ordenes_update"),
path("ordenes/eliminar/<int:pk>/", OrdenTrabajoDeleteView.as_view(), name="ordenes_delete"),
    # DISPOSITIVOS
    path("dispositivos/", DispositivoListView.as_view(), name="dispositivos_list"),
    path("dispositivos/nuevo/", DispositivoCreateView.as_view(), name="dispositivos_create"),
    path("dispositivos/<int:pk>/editar/", DispositivoUpdateView.as_view(), name="dispositivos_update"),
    path("dispositivos/<int:pk>/eliminar/", DispositivoDeleteView.as_view(), name="dispositivos_delete"),

    # FACTURAS
    path("facturas/", FacturaListView.as_view(), name="facturas_list"),
    path("facturas/<int:pk>/", FacturaDetailView.as_view(), name="facturas_detail"),
    path("facturas/nueva/", FacturaCreateView.as_view(), name="facturas_create"),
    path("facturas/<int:pk>/editar/", FacturaUpdateView.as_view(), name="facturas_update"),
    path("facturas/<int:pk>/eliminar/", FacturaDeleteView.as_view(), name="facturas_delete"),
    path("facturas/<int:pk>/pdf/", factura_pdf, name="factura_pdf"),
    path("facturas/<int:pk>/pago/", registrar_pago_factura, name="factura_pago"),
    path("facturas/ordenes_cliente/", obtener_ordenes_por_cliente, name="ordenes_por_cliente"),
    path("facturas/solicitudes_cliente/", solicitudes_cliente, name="solicitudes_cliente"),




    # PRESUPUESTOS
    path("presupuestos/", presupuesto_list, name="presupuesto_list"),
    path("presupuestos/nuevo-dinamico/", presupuesto_create_dinamico, name="presupuesto_create_dinamico"),
    path("presupuestos/aprobar/<int:pk>/", aprobar_presupuesto, name="aprobar_presupuesto"),

    # INVENTARIO
    path("insumos/", InsumoListView.as_view(), name="insumo_list"),
    path("insumos/nuevo/", InsumoCreateView.as_view(), name="insumo_create"),
    path("insumos/<int:pk>/editar/", InsumoUpdateView.as_view(), name="insumo_update"),
    path("insumos/<int:pk>/eliminar/", InsumoDeleteView.as_view(), name="insumo_delete"),
    path("movimientos/nuevo/", MovimientoCreateView.as_view(), name="movimiento_create"),
    path("ot/uso-insumo/nuevo/", UsoInsumoOTCreateView.as_view(), name="uso_insumo_ot_create"),

    # CAJA
    path("caja/", MovimientoCajaListView.as_view(), name="movimientos_caja"),
    path("caja/nuevo/", MovimientoCajaCreateView.as_view(), name="movimientos_caja_create"),
    path("caja/<int:pk>/editar/", MovimientoCajaUpdateView.as_view(), name="movimientos_caja_update"),
    path("caja/<int:pk>/eliminar/", MovimientoCajaDeleteView.as_view(), name="movimientos_caja_delete"),
    path("caja/cierre/", cierre_diario, name="cierre_diario"),
    path("cajas/", CajaListView.as_view(), name="caja_list"),
    path("cajas/nueva/", CajaCreateView.as_view(), name="caja_create"),
    path("cajas/<int:pk>/", CajaDetailView.as_view(), name="caja_detail"),
    path("cajas/<int:pk>/cerrar/", CajaCloseView.as_view(), name="caja_close"),
    path("caja/reabrir/", reabrir_caja, name="reabrir_caja"),
    path("cajas/<int:pk>/eliminar/", CajaDeleteView.as_view(), name="caja_delete"),


# PROVEEDORES
# ==========================
path("proveedores/", ProveedorListView.as_view(), name="proveedor_list"),
path("proveedores/nuevo/", ProveedorCreateView.as_view(), name="proveedor_create"),
path("proveedores/editar/<int:pk>/", ProveedorUpdateView.as_view(), name="proveedor_update"),
path("proveedores/estado/<int:pk>/", cambiar_estado_proveedor, name="proveedor_estado"),



    # REPORTES
    path("reportes/", ReporteDashboardView.as_view(), name="reportes_dashboard"),

    # REGISTRO DE USUARIOS
    path("registro/", RegistroUsuarioView.as_view(), name="registro_usuario"),

    # ESTADO DEL SISTEMA
    path("estado-sistema/", estado_sistema, name="estado_sistema"),
    path("estado-sistema/datos/", estado_sistema_datos, name="estado_sistema_datos"),

    # VENTAS
    path("ventas/directa/", venta_directa, name="venta_directa"),
    # RESERVAS
    path("reservas/", reserva_list, name="reservas_list"),
    path("reservas/nueva/", reserva_create, name="reservas_create"),
    path("reservas/<int:pk>/", reserva_detail, name="reservas_detail"),
    path(
        "reservas/<int:pk>/asociar-producto/",
        reserva_asociar_producto,
        name="reservas_asociar_producto",
    ),
    path("reservas/<int:pk>/cancelar/", reserva_cancelar, name="reservas_cancelar"),
    path(
        "reservas/<int:pk>/resolver-sena/",
        reserva_resolver_sena,
        name="reservas_resolver_sena",
    ),
    path("reservas/<int:pk>/convertir/", reserva_convertir, name="reservas_convertir"),
]
