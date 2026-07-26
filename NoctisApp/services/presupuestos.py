from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from NoctisApp.models import (
    Cliente,
    Dispositivo,
    Factura,
    FacturaProducto,
    FacturaServicio,
    Presupuesto,
    PresupuestoProducto,
    PresupuestoServicio,
    Producto,
    Servicio,
)
from NoctisApp.services.productos import ajustar_stock_producto


def _cantidades(lineas):
    resultado = defaultdict(int)
    for objeto_id, cantidad_cruda in lineas:
        if not objeto_id:
            continue
        try:
            cantidad = int(cantidad_cruda)
        except (TypeError, ValueError, InvalidOperation):
            raise ValidationError("Las cantidades deben ser números enteros.")
        if cantidad <= 0:
            raise ValidationError("Las cantidades deben ser mayores a cero.")
        resultado[int(objeto_id)] += cantidad
    return resultado


@transaction.atomic
def crear_presupuesto(*, cliente, dispositivo, productos, servicios, descuento=0, validez_hasta=None):
    cliente = Cliente.objects.get(pk=cliente.pk, activo=True)
    if dispositivo:
        dispositivo = Dispositivo.objects.get(pk=dispositivo.pk, id_cliente=cliente)
    if validez_hasta and validez_hasta < date.today():
        raise ValidationError("La fecha de validez no puede estar vencida.")
    try:
        descuento = Decimal(str(descuento or 0)).quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValidationError("El descuento indicado no es válido.")
    if descuento < 0:
        raise ValidationError("El descuento no puede ser negativo.")

    cantidades_productos = _cantidades(productos)
    cantidades_servicios = _cantidades(servicios)
    if not cantidades_productos and not cantidades_servicios:
        raise ValidationError("Debe incluir al menos un producto o servicio.")

    productos_db = {
        obj.pk: obj for obj in Producto.objects.filter(pk__in=cantidades_productos, activo=True)
    }
    servicios_db = {
        obj.pk: obj for obj in Servicio.objects.filter(pk__in=cantidades_servicios, activo=True)
    }
    if len(productos_db) != len(cantidades_productos):
        raise ValidationError("Uno de los productos no existe o está inactivo.")
    if len(servicios_db) != len(cantidades_servicios):
        raise ValidationError("Uno de los servicios no existe o está inactivo.")

    presupuesto = Presupuesto.objects.create(
        id_cliente=cliente,
        id_dispositivo=dispositivo,
        validez_hasta=validez_hasta,
        subtotal=Decimal("0.00"),
        descuento=Decimal("0.00"),
        total=Decimal("0.00"),
        estado="Pendiente",
    )
    for producto_id, cantidad in cantidades_productos.items():
        producto = productos_db[producto_id]
        PresupuestoProducto.objects.create(
            id_presupuesto=presupuesto,
            id_producto=producto,
            descripcion=producto.descripcion or producto.nombre,
            cantidad=cantidad,
            precio_unitario=producto.precio_lista,
        )
    for servicio_id, cantidad in cantidades_servicios.items():
        servicio = servicios_db[servicio_id]
        PresupuestoServicio.objects.create(
            id_presupuesto=presupuesto,
            id_servicio=servicio,
            descripcion=servicio.descripcion or servicio.nombre,
            cantidad=cantidad,
            precio_unitario=servicio.precio_base,
        )

    presupuesto.refresh_from_db()
    if descuento > presupuesto.subtotal:
        raise ValidationError("El descuento no puede superar el subtotal.")
    presupuesto.descuento = descuento
    presupuesto.total = (presupuesto.subtotal - descuento).quantize(Decimal("0.01"))
    presupuesto.save(update_fields=["descuento", "total", "ultima_modificacion"])
    return presupuesto


@transaction.atomic
def aprobar_presupuesto(presupuesto, *, user=None):
    presupuesto = (
        Presupuesto.objects.select_for_update()
        .select_related("id_cliente")
        .get(pk=presupuesto.pk)
    )
    factura_existente = Factura.objects.filter(id_presupuesto=presupuesto).first()
    if factura_existente:
        return factura_existente, False
    if presupuesto.estado != "Pendiente":
        raise ValidationError("Sólo se pueden aprobar presupuestos pendientes.")
    if presupuesto.vencido():
        presupuesto.estado = "Vencido"
        presupuesto.save(update_fields=["estado", "ultima_modificacion"])
        raise ValidationError("El presupuesto está vencido y no puede aprobarse.")

    items_producto = list(presupuesto.productos.select_related("id_producto"))
    productos = {
        obj.pk: obj
        for obj in Producto.objects.select_for_update().filter(
            pk__in=[item.id_producto_id for item in items_producto]
        )
    }
    for item in items_producto:
        producto = productos[item.id_producto_id]
        if not producto.activo or producto.stock < item.cantidad:
            raise ValidationError(
                f"Stock insuficiente para {producto.nombre}. Disponible: {producto.stock}."
            )

    subtotal = presupuesto.subtotal.quantize(Decimal("0.01"))
    neto = presupuesto.total.quantize(Decimal("0.01"))
    impuestos = (neto * Decimal("0.21")).quantize(Decimal("0.01"))
    factura = Factura.objects.create(
        id_cliente=presupuesto.id_cliente,
        id_presupuesto=presupuesto,
        punto_venta=1,
        nro_comprobante=int(timezone.now().strftime("%y%m%d%H%M%S%f")),
        subtotal=subtotal,
        descuento=presupuesto.descuento,
        impuestos=impuestos,
        total=neto + impuestos,
        estado="emitida",
        tipo="presupuesto",
    )
    for item in items_producto:
        producto = productos[item.id_producto_id]
        FacturaProducto.objects.create(
            id_factura=factura,
            id_producto=producto,
            descripcion=item.descripcion,
            cantidad=item.cantidad,
            precio_unitario=item.precio_unitario,
        )
        ajustar_stock_producto(
            producto=producto,
            cantidad=item.cantidad,
            tipo="venta",
            motivo=f"Aprobación del presupuesto #{presupuesto.pk}",
            user=user,
            factura=factura,
        )
    for item in presupuesto.servicios.select_related("id_servicio"):
        FacturaServicio.objects.create(
            id_factura=factura,
            id_servicio=item.id_servicio,
            descripcion=item.descripcion,
            cantidad=item.cantidad,
            precio_unitario=item.precio_unitario,
        )

    presupuesto.estado = "Aprobado"
    presupuesto.save(update_fields=["estado", "ultima_modificacion"])
    return factura, True
