from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from NoctisApp.models import Cliente, Factura, FacturaProducto, Producto
from NoctisApp.services.finanzas import registrar_pago
from NoctisApp.services.productos import (
    ajustar_stock_producto,
    stock_disponible_producto,
)


@transaction.atomic
def crear_venta_directa(
    cliente,
    lineas,
    medio_pago,
    empleado=None,
    datos_tarjeta=None,
    crear_cliente=False,
):
    """Crea factura, descuenta stock y registra el pago como una sola operación."""
    if crear_cliente:
        if cliente.pk:
            raise ValidationError("El cliente nuevo no puede ser un cliente ya registrado.")
        cliente.full_clean()
        cliente.save()
    else:
        if not cliente.pk:
            raise ValidationError("Debe seleccionar un cliente registrado.")
        cliente = Cliente.objects.get(pk=cliente.pk, activo=True)
    cantidades = defaultdict(int)

    for producto_id, cantidad_cruda in lineas:
        try:
            cantidad = int(cantidad_cruda)
        except (TypeError, ValueError, InvalidOperation):
            raise ValidationError("Todas las cantidades deben ser números enteros.")
        if cantidad <= 0:
            raise ValidationError("Todas las cantidades deben ser mayores a cero.")
        cantidades[int(producto_id)] += cantidad

    if not cantidades:
        raise ValidationError("Debe seleccionar al menos un producto.")

    productos = {
        producto.pk: producto
        for producto in Producto.objects.select_for_update().filter(pk__in=cantidades)
    }
    if len(productos) != len(cantidades):
        raise ValidationError("Uno de los productos seleccionados no existe.")

    subtotal = Decimal("0.00")
    for producto_id, cantidad in cantidades.items():
        producto = productos[producto_id]
        if not producto.activo:
            raise ValidationError(f"El producto '{producto.nombre}' está inactivo.")
        disponible = stock_disponible_producto(producto)
        if disponible < cantidad:
            raise ValidationError(
                f"Stock insuficiente para {producto.nombre}. "
                f"Disponible no comprometido: {disponible}."
            )
        subtotal += producto.precio_lista * cantidad

    subtotal = subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    impuestos = (subtotal * Decimal("0.21")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total = subtotal + impuestos
    comprobante = int(timezone.now().strftime("%y%m%d%H%M%S%f"))

    factura = Factura.objects.create(
        id_cliente=cliente,
        cliente_nombre_snapshot=cliente.nombre,
        cliente_apellido_snapshot=cliente.apellido,
        cliente_dni_snapshot=cliente.dni,
        cliente_cuit_snapshot=cliente.cuit,
        cliente_email_snapshot=cliente.email,
        cliente_telefono_snapshot=cliente.telefono,
        punto_venta=1,
        nro_comprobante=comprobante,
        subtotal=subtotal,
        impuestos=impuestos,
        total=total,
        estado="emitida",
        tipo="directa",
    )

    for producto_id, cantidad in cantidades.items():
        producto = productos[producto_id]
        FacturaProducto.objects.create(
            id_factura=factura,
            id_producto=producto,
            descripcion=producto.nombre,
            cantidad=cantidad,
            precio_unitario=producto.precio_lista,
        )
        ajustar_stock_producto(
            producto=producto,
            cantidad=cantidad,
            tipo="venta",
            motivo=f"Venta directa #{factura.pk}",
            user=getattr(empleado, "usuario", None),
            factura=factura,
        )

    registrar_pago(
        factura=factura,
        monto=total,
        medio=medio_pago,
        referencia=(datos_tarjeta or {}).get("referencia") or None
        if medio_pago == "Tarjeta"
        else f"Venta directa #{factura.id_factura}",
        empleado=empleado,
        datos_tarjeta=datos_tarjeta,
    )
    factura.refresh_from_db()
    return factura
