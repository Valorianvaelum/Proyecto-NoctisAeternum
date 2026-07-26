from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from NoctisApp.models import Factura, FacturaProducto, FacturaServicio, OrdenTrabajo, SolicitudServicio


@transaction.atomic
def crear_factura_servicio(*, cliente, ot=None, solicitud=None, punto_venta, nro_comprobante):
    if bool(ot) == bool(solicitud):
        raise ValidationError("Debe seleccionar una OT o una solicitud, pero no ambas.")

    factura = Factura(
        id_cliente=cliente,
        id_ot=ot,
        id_solicitud=solicitud,
        punto_venta=punto_venta,
        nro_comprobante=nro_comprobante,
        tipo="servicio",
        estado="emitida",
    )

    if ot:
        ot = OrdenTrabajo.objects.select_for_update().get(pk=ot.pk)
        if ot.id_cliente_id != cliente.pk or ot.estado not in {"Finalizada", "Entregada"}:
            raise ValidationError("La OT debe pertenecer al cliente y estar finalizada o entregada.")
        if Factura.objects.filter(id_ot=ot).exclude(estado="anulada").exists():
            raise ValidationError("La OT ya posee una factura vigente.")
    else:
        solicitud = SolicitudServicio.objects.select_for_update().select_related("servicio").get(pk=solicitud.pk)
        if solicitud.cliente_id != cliente.pk or solicitud.estado != "Finalizado":
            raise ValidationError("La solicitud debe pertenecer al cliente y estar finalizada.")
        if Factura.objects.filter(id_solicitud=solicitud).exclude(estado="anulada").exists():
            raise ValidationError("La solicitud ya posee una factura vigente.")

    factura.subtotal = Decimal("0.00")
    factura.impuestos = Decimal("0.00")
    factura.total = Decimal("0.00")
    factura.save()

    if ot:
        for item in ot.productos.select_related("id_producto"):
            FacturaProducto.objects.create(
                id_factura=factura,
                id_producto=item.id_producto,
                descripcion=item.descripcion,
                cantidad=item.cantidad,
                precio_unitario=item.precio_unitario,
            )
        for item in ot.servicios.select_related("id_servicio"):
            FacturaServicio.objects.create(
                id_factura=factura,
                id_servicio=item.id_servicio,
                descripcion=item.descripcion,
                cantidad=item.cantidad,
                precio_unitario=item.precio_unitario,
            )
    else:
        FacturaServicio.objects.create(
            id_factura=factura,
            id_servicio=solicitud.servicio,
            descripcion=solicitud.observaciones or solicitud.servicio.nombre,
            cantidad=1,
            precio_unitario=solicitud.servicio.precio_base,
        )

    subtotal = sum(
        (item.subtotal for item in factura.items_producto.all()), Decimal("0.00")
    ) + sum((item.subtotal for item in factura.items_servicio.all()), Decimal("0.00"))
    factura.subtotal = subtotal
    factura.impuestos = (subtotal * Decimal("0.21")).quantize(Decimal("0.01"))
    factura.total = factura.subtotal + factura.impuestos
    factura.save(update_fields=["subtotal", "impuestos", "total", "ultima_modificacion"])
    return factura
