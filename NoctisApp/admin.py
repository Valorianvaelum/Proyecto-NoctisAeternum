from django.contrib import admin
from . import models

# =========================
# Personalización del sitio
# =========================
admin.site.site_header = "Noctis • Administración"
admin.site.site_title = "Noctis Admin"
admin.site.index_title = "Panel de control"

# =========================
# Helpers / Mixins
# =========================
class PKReadonlyAdmin(admin.ModelAdmin):
    """Hace readonly la PK (ej: id_cliente, id_ot)."""
    def get_readonly_fields(self, request, obj=None):
        pk_name = self.model._meta.pk.name
        base = super().get_readonly_fields(request, obj) or ()
        return tuple(set(base + (pk_name,)))


# =========================
# Inlines
# =========================
class FacturaProductoInline(admin.TabularInline):
    model = models.FacturaProducto
    extra = 0
    autocomplete_fields = ("id_producto",)
    fields = ("id_producto", "descripcion", "cantidad", "precio_unitario", "subtotal")

class FacturaServicioInline(admin.TabularInline):
    model = models.FacturaServicio
    extra = 0
    autocomplete_fields = ("id_servicio",)
    fields = ("id_servicio", "descripcion", "cantidad", "precio_unitario", "subtotal")

class OtProductoInline(admin.TabularInline):
    model = models.OtProducto
    extra = 0
    autocomplete_fields = ("id_producto",)
    fields = ("id_producto", "descripcion", "cantidad", "precio_unitario", "subtotal")

class OtServicioInline(admin.TabularInline):
    model = models.OtServicio
    extra = 0
    autocomplete_fields = ("id_servicio",)
    fields = ("id_servicio", "descripcion", "cantidad", "precio_unitario", "subtotal")

class PresupuestoProductoInline(admin.TabularInline):
    model = models.PresupuestoProducto
    extra = 0
    autocomplete_fields = ("id_producto",)
    fields = ("id_producto", "descripcion", "cantidad", "precio_unitario", "subtotal")

class PresupuestoServicioInline(admin.TabularInline):
    model = models.PresupuestoServicio
    extra = 0
    autocomplete_fields = ("id_servicio",)
    fields = ("id_servicio", "descripcion", "cantidad", "precio_unitario", "subtotal")


# =========================
# Acciones comunes
# =========================
@admin.action(description="Marcar seleccionadas como PAGADAS")
def marcar_pagada(modeladmin, request, queryset):
    queryset.update(estado="pagada")

@admin.action(description="Marcar seleccionadas como EMITIDAS")
def marcar_emitida(modeladmin, request, queryset):
    queryset.update(estado="emitida")

@admin.action(description="Marcar seleccionadas como FINALIZADAS")
def marcar_finalizada(modeladmin, request, queryset):
    actualizadas = 0
    for orden in queryset.exclude(estado__in=("Finalizada", "Entregada", "Cancelada")):
        orden.finalizar()
        actualizadas += 1
    modeladmin.message_user(request, f"Órdenes finalizadas: {actualizadas}.")

# =========================
# Registro de modelos
# =========================
@admin.register(models.Cliente)
class ClienteAdmin(PKReadonlyAdmin):
    list_display = ("id_cliente", "apellido", "nombre", "dni", "telefono", "email")
    search_fields = ("apellido", "nombre", "dni", "email", "telefono")
    ordering = ("apellido", "nombre")
    list_per_page = 25


@admin.register(models.Empleado)
class EmpleadoAdmin(admin.ModelAdmin):
    list_display = ("id_empleado", "apellido", "nombre", "dni", "email", "rol", "activo", "fecha_alta")
    search_fields = ("apellido", "nombre", "dni", "email", "rol")
    list_filter = ("rol", "activo", "fecha_alta")


@admin.register(models.Proveedor)
class ProveedorAdmin(PKReadonlyAdmin):
    list_display = ("id_proveedor", "razon_social", "cuit", "telefono", "email")
    search_fields = ("razon_social", "cuit", "email", "telefono")
    ordering = ("razon_social",)


@admin.register(models.Producto)
class ProductoAdmin(PKReadonlyAdmin):
    list_display = ("id_producto", "nombre", "id_proveedor", "precio_lista", "stock")
    search_fields = ("nombre",)
    list_filter = ("id_proveedor",)
    autocomplete_fields = ("id_proveedor",)
    list_select_related = ("id_proveedor",)


@admin.register(models.MovimientoProducto)
class MovimientoProductoAdmin(admin.ModelAdmin):
    list_display = (
        "fecha", "producto", "tipo", "cantidad", "stock_anterior", "stock_posterior", "motivo"
    )
    list_filter = ("tipo", "fecha")
    search_fields = ("producto__nombre", "motivo")
    readonly_fields = (
        "producto", "tipo", "cantidad", "stock_anterior", "stock_posterior",
        "motivo", "factura", "creado_por", "fecha",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.Caja)
class CajaAdmin(PKReadonlyAdmin):
    list_display = ("id_caja", "nombre", "saldo_inicial", "saldo_actual", "habilitada", "fecha_apertura", "usuario_responsable")
    list_filter = ("habilitada",)
    search_fields = ("nombre", "descripcion")
    readonly_fields = ("fecha_apertura", "fecha_cierre", "saldo_actual")


@admin.register(models.MovimientoCaja)
class MovimientoCajaAdmin(PKReadonlyAdmin):
    list_display = ("id_movimiento", "caja", "fecha", "tipo", "monto")
    list_filter = ("tipo", "fecha")
    date_hierarchy = "fecha"
    autocomplete_fields = ("caja", "empleado")
    list_select_related = ("caja", "empleado")
    search_fields = ("descripcion", "caja__nombre", "empleado__nombre")
    ordering = ("-fecha",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False




@admin.register(models.Dispositivo)
class DispositivoAdmin(PKReadonlyAdmin):
    list_display = ("id_dispositivo", "tipo", "marca", "modelo", "id_cliente")
    search_fields = ("tipo", "marca", "modelo", "descripcion")
    list_filter = ("tipo", "marca")
    autocomplete_fields = ("id_cliente",)
    list_select_related = ("id_cliente",)


@admin.register(models.OrdenTrabajo)
class OrdenTrabajoAdmin(PKReadonlyAdmin):
    list_display = ("id_ot", "id_cliente", "id_dispositivo", "id_empleado", "estado", "fecha_ingreso", "fecha_cierre")
    list_filter = ("estado", "fecha_ingreso", "fecha_cierre")
    date_hierarchy = "fecha_ingreso"
    search_fields = ("diagnostico", "id_ot")
    autocomplete_fields = ("id_cliente", "id_dispositivo", "id_empleado")
    list_select_related = ("id_cliente", "id_dispositivo", "id_empleado")
    inlines = (OtProductoInline, OtServicioInline)
    actions = (marcar_finalizada,)


@admin.register(models.Servicio)
class ServicioAdmin(PKReadonlyAdmin):
    list_display = ("id_servicio", "nombre", "precio_base")
    search_fields = ("nombre",)


@admin.register(models.Factura)
class FacturaAdmin(PKReadonlyAdmin):
    list_display = ("id_factura", "punto_venta", "nro_comprobante", "id_cliente", "id_ot", "fecha", "total", "estado")
    list_filter = ("estado", "fecha", "punto_venta")
    date_hierarchy = "fecha"
    search_fields = ("nro_comprobante",)
    autocomplete_fields = ("id_cliente", "id_ot")
    list_select_related = ("id_cliente", "id_ot")
    readonly_fields = ("subtotal", "impuestos", "total", "estado", "tipo", "fecha")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.FacturaProducto)
class FacturaProductoAdmin(PKReadonlyAdmin):
    list_display = ("id_fact_prod", "id_factura", "id_producto", "cantidad", "precio_unitario", "subtotal")
    autocomplete_fields = ("id_factura", "id_producto")
    list_select_related = ("id_factura", "id_producto")


@admin.register(models.FacturaServicio)
class FacturaServicioAdmin(PKReadonlyAdmin):
    list_display = ("pk", "id_factura", "id_servicio", "cantidad", "precio_unitario", "subtotal")


@admin.register(models.Pago)
class PagoAdmin(PKReadonlyAdmin):
    list_display = ("id_pago", "id_factura", "fecha", "monto", "medio", "referencia")
    list_filter = ("medio", "fecha")
    date_hierarchy = "fecha"
    search_fields = ("referencia",)
    autocomplete_fields = ("id_factura",)
    list_select_related = ("id_factura",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.Insumo)
class InsumoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "categoria", "cantidad", "stock_minimo", "precio_unitario", "proveedor", "activo")
    list_filter = ("categoria", "activo")
    search_fields = ("nombre", "categoria", "proveedor")
    list_editable = ("cantidad", "stock_minimo", "precio_unitario", "activo")
    ordering = ("nombre",)


@admin.register(models.MovimientoInsumo)
class MovimientoInsumoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "tipo", "insumo", "cantidad", "motivo", "orden_trabajo", "creado_por")
    list_filter = ("tipo", "fecha")
    search_fields = ("insumo__nombre", "motivo", "orden_trabajo__id_ot")
    date_hierarchy = "fecha"
    ordering = ("-fecha",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.UsoInsumoOT)
class UsoInsumoOTAdmin(admin.ModelAdmin):
    list_display = ("fecha", "orden_trabajo", "insumo", "cantidad", "detalle", "creado_por")
    list_filter = ("fecha", "insumo")
    search_fields = ("orden_trabajo__id_ot", "insumo__nombre", "detalle")
    date_hierarchy = "fecha"
    ordering = ("-fecha",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
