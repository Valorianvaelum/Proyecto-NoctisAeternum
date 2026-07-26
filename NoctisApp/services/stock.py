# services/stock.py
from django.db import transaction
from django.core.exceptions import ValidationError

from ..models import Insumo, MovimientoInsumo, UsoInsumoOT

@transaction.atomic
def registrar_entrada(insumo: Insumo, cantidad: int, motivo: str = "", user=None) -> MovimientoInsumo:
    if cantidad <= 0:
        raise ValidationError("La cantidad de entrada debe ser mayor a 0.")
    insumo_bloqueado = Insumo.objects.select_for_update().get(pk=insumo.pk)
    insumo_bloqueado.cantidad += cantidad
    insumo_bloqueado.save(update_fields=["cantidad", "ultima_modificacion"])
    insumo.cantidad = insumo_bloqueado.cantidad
    mov = MovimientoInsumo.objects.create(
        insumo=insumo_bloqueado,
        tipo="entrada",
        cantidad=cantidad,
        motivo=motivo or "Reposición de stock",
        creado_por=user
    )
    return mov


@transaction.atomic
def registrar_salida(insumo: Insumo, cantidad: int, motivo: str = "", user=None, orden_trabajo=None) -> MovimientoInsumo:
    if cantidad <= 0:
        raise ValidationError("La cantidad de salida debe ser mayor a 0.")
    insumo_bloqueado = Insumo.objects.select_for_update().get(pk=insumo.pk)
    if insumo_bloqueado.cantidad < cantidad:
        raise ValidationError(
            f"Stock insuficiente de '{insumo_bloqueado.nombre}'. Disponible: {insumo_bloqueado.cantidad}"
        )
    insumo_bloqueado.cantidad -= cantidad
    insumo_bloqueado.save(update_fields=["cantidad", "ultima_modificacion"])
    insumo.cantidad = insumo_bloqueado.cantidad
    mov = MovimientoInsumo.objects.create(
        insumo=insumo_bloqueado,
        tipo="salida",
        cantidad=cantidad,
        motivo=motivo or "Uso de insumo",
        creado_por=user,
        orden_trabajo=orden_trabajo
    )
    return mov


@transaction.atomic
def usar_insumo_en_ot(orden_trabajo, insumo: Insumo, cantidad: int, detalle: str = "", user=None) -> UsoInsumoOT:
    """
    Crea el uso (registro puente) y descuenta stock con su movimiento de salida.
    """
    registrar_salida(
        insumo=insumo,
        cantidad=cantidad,
        motivo=detalle or f"Uso en OT #{orden_trabajo.pk}",
        user=user,
        orden_trabajo=orden_trabajo
    )
    return UsoInsumoOT.objects.create(
        orden_trabajo=orden_trabajo,
        insumo=insumo,
        cantidad=cantidad,
        detalle=detalle,
        creado_por=user,
    )
