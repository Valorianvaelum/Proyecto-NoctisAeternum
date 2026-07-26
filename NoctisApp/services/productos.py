from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from NoctisApp.models import MovimientoProducto, Producto


def stock_reservado_producto(producto, excluir_reserva=None):
    from NoctisApp.models import Reserva

    reservas = Reserva.objects.filter(
        producto=producto,
        origen="PRODUCTO_FISICO",
        estado__in=Reserva.ESTADOS_ACTIVOS,
    )
    if excluir_reserva is not None:
        reservas = reservas.exclude(pk=excluir_reserva.pk)
    return reservas.aggregate(total=Sum("cantidad"))["total"] or 0


def stock_disponible_producto(producto, excluir_reserva=None):
    return producto.stock - stock_reservado_producto(producto, excluir_reserva)


@transaction.atomic
def ajustar_stock_producto(
    *,
    producto,
    cantidad,
    tipo,
    motivo,
    user=None,
    factura=None,
    reserva_excluida=None,
):
    if tipo not in {"entrada", "salida", "ajuste", "venta"}:
        raise ValidationError("Tipo de movimiento de producto inválido.")
    try:
        cantidad = int(cantidad)
    except (TypeError, ValueError):
        raise ValidationError("La cantidad debe ser un número entero.")
    if cantidad <= 0:
        raise ValidationError("La cantidad debe ser mayor a cero.")
    if not motivo or not motivo.strip():
        raise ValidationError("Debe indicar el motivo del movimiento.")

    producto_bloqueado = Producto.objects.select_for_update().get(pk=producto.pk)
    anterior = producto_bloqueado.stock
    if tipo != "entrada":
        disponible = stock_disponible_producto(
            producto_bloqueado, excluir_reserva=reserva_excluida
        )
        if disponible < cantidad:
            raise ValidationError(
                f"Stock disponible insuficiente para {producto_bloqueado.nombre}. "
                f"Disponible no comprometido: {disponible}."
            )
    posterior = anterior + cantidad if tipo == "entrada" else anterior - cantidad
    if posterior < 0:
        raise ValidationError(
            f"Stock insuficiente para {producto_bloqueado.nombre}. Disponible: {anterior}."
        )
    producto_bloqueado.stock = posterior
    producto_bloqueado.save(update_fields=["stock", "ultima_modificacion"])
    producto.stock = posterior
    return MovimientoProducto.objects.create(
        producto=producto_bloqueado,
        tipo=tipo,
        cantidad=cantidad,
        stock_anterior=anterior,
        stock_posterior=posterior,
        motivo=motivo.strip(),
        factura=factura,
        creado_por=user,
    )
