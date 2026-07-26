from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from NoctisApp.models import Caja, Factura, MovimientoCaja, Pago
from NoctisApp.services.productos import ajustar_stock_producto


def _importe(valor):
    try:
        return Decimal(str(valor).replace(",", ".")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError("El importe ingresado no es válido.")


def _normalizar_datos_tarjeta(monto, medio, datos_tarjeta):
    datos = datos_tarjeta or {}
    if medio != "Tarjeta":
        if any(valor not in (None, "", "0", 0) for valor in datos.values()):
            raise ValidationError("Los datos de tarjeta sólo corresponden a pagos con tarjeta.")
        return {}

    tipo = datos.get("tipo_tarjeta")
    banco = datos.get("banco_emisor")
    marca = datos.get("marca_tarjeta")
    if tipo not in dict(Pago.TIPOS_TARJETA):
        raise ValidationError("Debe seleccionar un tipo de tarjeta válido.")
    if banco not in dict(Pago.BANCOS_TARJETA):
        raise ValidationError("Debe seleccionar un banco o entidad válido.")
    if marca not in dict(Pago.MARCAS_TARJETA):
        raise ValidationError("Debe seleccionar una marca de tarjeta válida.")

    if tipo == "Debito":
        cuotas = 1
        porcentaje = Decimal("0.00")
    else:
        try:
            cuotas = int(datos.get("cuotas"))
        except (TypeError, ValueError):
            raise ValidationError("La cantidad de cuotas debe ser un número entero.")
        if cuotas < 1:
            raise ValidationError("La cantidad de cuotas debe ser mayor o igual a uno.")
        porcentaje = _importe(datos.get("porcentaje_recargo", "0"))
        if porcentaje < 0:
            raise ValidationError("El porcentaje de recargo no puede ser negativo.")

    importe_recargo = (monto * porcentaje / Decimal("100")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total_cobrado = monto + importe_recargo
    return {
        "tipo_tarjeta": tipo,
        "banco_emisor": banco,
        "marca_tarjeta": marca,
        "cuotas": cuotas,
        "porcentaje_recargo": porcentaje,
        "importe_base": monto,
        "importe_recargo": importe_recargo,
        "total_cobrado": total_cobrado,
    }


def _caja_activa_bloqueada():
    return (
        Caja.objects.select_for_update()
        .filter(habilitada=True)
        .order_by("-fecha_apertura")
        .first()
    )


@transaction.atomic
def registrar_movimiento_caja_automatico(
    tipo,
    concepto,
    monto,
    empleado=None,
    pago=None,
    sena_reserva=None,
    devolucion_sena_reserva=None,
    caja=None,
    reverso_de=None,
):
    """Registra una sola vez el asiento y actualiza el saldo bajo bloqueo."""
    if tipo not in {"ingreso", "egreso"}:
        raise ValidationError("El movimiento debe ser un ingreso o un egreso.")

    monto = _importe(monto)
    if monto <= 0:
        raise ValidationError("El monto debe ser mayor a cero.")

    if pago and MovimientoCaja.objects.filter(pago=pago).exists():
        return MovimientoCaja.objects.get(pago=pago)
    if sena_reserva and MovimientoCaja.objects.filter(sena_reserva=sena_reserva).exists():
        return MovimientoCaja.objects.get(sena_reserva=sena_reserva)
    if (
        devolucion_sena_reserva
        and MovimientoCaja.objects.filter(
            devolucion_sena_reserva=devolucion_sena_reserva
        ).exists()
    ):
        return MovimientoCaja.objects.get(
            devolucion_sena_reserva=devolucion_sena_reserva
        )

    if caja is None:
        caja = _caja_activa_bloqueada()
    else:
        caja = Caja.objects.select_for_update().get(pk=caja.pk)

    if not caja or not caja.habilitada:
        raise ValidationError("No hay una caja abierta para registrar el movimiento.")

    nuevo_saldo = caja.saldo_actual + monto if tipo == "ingreso" else caja.saldo_actual - monto
    if nuevo_saldo < 0:
        raise ValidationError("El saldo de la caja no puede quedar negativo.")

    movimiento = MovimientoCaja.objects.create(
        caja=caja,
        empleado=empleado,
        pago=pago,
        sena_reserva=sena_reserva,
        devolucion_sena_reserva=devolucion_sena_reserva,
        reverso_de=reverso_de,
        tipo=tipo,
        descripcion=concepto,
        monto=monto,
        saldo_resultante=nuevo_saldo,
        fecha=timezone.now(),
    )
    caja.saldo_actual = nuevo_saldo
    caja.save(update_fields=["saldo_actual", "ultima_modificacion"])
    return movimiento


@transaction.atomic
def registrar_pago(
    factura,
    monto,
    medio="Efectivo",
    referencia=None,
    empleado=None,
    datos_tarjeta=None,
    afectar_caja=True,
):
    factura = Factura.objects.select_for_update().get(pk=factura.pk)
    if factura.estado == "anulada":
        raise ValidationError("No se puede pagar una factura anulada.")

    monto = _importe(monto)
    pagado = factura.pagos.aggregate(total=Sum("monto"))["total"] or Decimal("0.00")
    if monto <= 0 or pagado + monto > factura.total:
        raise ValidationError("El pago debe ser positivo y no superar el saldo pendiente.")

    datos_pago_tarjeta = _normalizar_datos_tarjeta(monto, medio, datos_tarjeta)

    pago = Pago.objects.create(
        id_factura=factura,
        monto=monto,
        medio=medio,
        referencia=referencia,
        **datos_pago_tarjeta,
    )

    # Solo el efectivo modifica el dinero físico de la caja.
    if medio == "Efectivo" and afectar_caja:
        registrar_movimiento_caja_automatico(
            tipo="ingreso",
            concepto=f"Pago de factura #{factura.id_factura}",
            monto=monto,
            empleado=empleado,
            pago=pago,
        )

    factura.estado = "pagada" if pagado + monto == factura.total else "pendiente"
    factura.save(update_fields=["estado", "ultima_modificacion"])
    return pago


@transaction.atomic
def anular_factura(factura, empleado=None):
    factura = Factura.objects.select_for_update().get(pk=factura.pk)
    if factura.estado == "anulada":
        return factura

    for pago in factura.pagos.select_related("movimiento_caja"):
        movimiento = getattr(pago, "movimiento_caja", None)
        if movimiento and not hasattr(movimiento, "movimiento_reverso"):
            registrar_movimiento_caja_automatico(
                tipo="egreso",
                concepto=f"Reverso por anulación de factura #{factura.id_factura}",
                monto=movimiento.monto,
                empleado=empleado,
                reverso_de=movimiento,
            )

    if factura.tipo in {"directa", "presupuesto"}:
        for item in factura.items_producto.select_related("id_producto"):
            ajustar_stock_producto(
                producto=item.id_producto,
                cantidad=int(item.cantidad),
                tipo="entrada",
                motivo=f"Anulación de factura #{factura.pk}",
                user=getattr(empleado, "usuario", None),
                factura=factura,
            )

    factura.estado = "anulada"
    factura.save(update_fields=["estado", "ultima_modificacion"])
    return factura


@transaction.atomic
def cerrar_caja_automatica(caja=None):
    if caja is None:
        caja = _caja_activa_bloqueada()
    else:
        caja = Caja.objects.select_for_update().get(pk=caja.pk, habilitada=True)
    if not caja:
        return None
    caja.cerrar()
    return caja
