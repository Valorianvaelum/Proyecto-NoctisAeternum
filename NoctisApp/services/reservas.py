from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from NoctisApp.models import (
    Cliente,
    Factura,
    FacturaProducto,
    Pago,
    Producto,
    Reserva,
    SenaReserva,
)
from NoctisApp.services.finanzas import (
    _importe,
    _normalizar_datos_tarjeta,
    registrar_movimiento_caja_automatico,
    registrar_pago,
)
from NoctisApp.services.productos import (
    ajustar_stock_producto,
    stock_disponible_producto,
)


def _entero_positivo(valor, mensaje):
    try:
        numero = int(valor)
    except (TypeError, ValueError, InvalidOperation):
        raise ValidationError(mensaje)
    if numero <= 0:
        raise ValidationError(mensaje)
    return numero


@transaction.atomic
def crear_reserva(
    *,
    cliente,
    crear_cliente,
    producto,
    producto_descripcion,
    origen,
    cantidad,
    precio_referencia,
    fecha_limite,
    observaciones=None,
    empleado=None,
    datos_sena=None,
):
    if crear_cliente:
        if cliente.pk:
            raise ValidationError("El cliente nuevo no puede estar registrado previamente.")
        cliente.full_clean()
        cliente.save()
    else:
        if not cliente.pk:
            raise ValidationError("Debe seleccionar un cliente registrado.")
        cliente = Cliente.objects.get(pk=cliente.pk, activo=True)

    if origen not in dict(Reserva.ORIGENES):
        raise ValidationError("El origen de la reserva no es válido.")
    cantidad = _entero_positivo(cantidad, "La cantidad debe ser mayor a cero.")
    precio_referencia = _importe(precio_referencia)
    if precio_referencia <= 0:
        raise ValidationError("El precio de referencia debe ser mayor a cero.")
    if not fecha_limite or fecha_limite < timezone.localdate():
        raise ValidationError("La fecha límite no puede ser anterior a hoy.")

    if producto:
        producto = Producto.objects.select_for_update().get(
            pk=producto.pk, activo=True
        )
    if origen == "PRODUCTO_FISICO":
        if not producto:
            raise ValidationError("Debe seleccionar un producto físico.")
        disponible = stock_disponible_producto(producto)
        if disponible < cantidad:
            raise ValidationError(
                f"No hay stock disponible suficiente. Disponible no comprometido: {disponible}."
            )

    descripcion = (producto_descripcion or "").strip()
    if not descripcion and producto:
        descripcion = producto.nombre
    if not descripcion:
        raise ValidationError("Debe indicar el producto o una descripción histórica.")

    reserva = Reserva.objects.create(
        cliente=cliente,
        cliente_nombre_snapshot=cliente.nombre,
        cliente_apellido_snapshot=cliente.apellido,
        cliente_dni_snapshot=cliente.dni,
        cliente_cuit_snapshot=cliente.cuit,
        cliente_email_snapshot=cliente.email,
        cliente_telefono_snapshot=cliente.telefono,
        producto=producto,
        producto_nombre_snapshot=descripcion,
        origen=origen,
        cantidad=cantidad,
        precio_referencia=precio_referencia,
        fecha_limite=fecha_limite,
        observaciones=(observaciones or "").strip() or None,
        empleado_creador=empleado,
    )

    if datos_sena and datos_sena.get("monto") not in (None, "", 0, "0"):
        registrar_sena_reserva(
            reserva=reserva,
            monto=datos_sena.get("monto"),
            medio=datos_sena.get("medio"),
            referencia=datos_sena.get("referencia"),
            datos_tarjeta=datos_sena.get("datos_tarjeta"),
            empleado=empleado,
        )
    return reserva


@transaction.atomic
def registrar_sena_reserva(
    *, reserva, monto, medio, referencia=None, datos_tarjeta=None, empleado=None
):
    reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
    if hasattr(reserva, "sena"):
        return reserva.sena
    if not reserva.activa:
        raise ValidationError("Sólo una reserva activa puede recibir una seña.")

    monto = _importe(monto)
    if monto <= 0:
        raise ValidationError("La seña debe ser mayor a cero.")
    if monto > reserva.total_estimado:
        raise ValidationError("La seña no puede superar el total estimado de la reserva.")
    if medio not in dict(Pago.MEDIOS) or medio == "Otro":
        raise ValidationError("Debe seleccionar un medio de seña válido.")

    datos_normalizados = _normalizar_datos_tarjeta(
        monto, medio, datos_tarjeta
    )
    sena = SenaReserva.objects.create(
        reserva=reserva,
        monto=monto,
        medio=medio,
        referencia=(referencia or "").strip() or None,
        **datos_normalizados,
    )
    if medio == "Efectivo":
        registrar_movimiento_caja_automatico(
            tipo="ingreso",
            concepto=f"Seña de reserva #{reserva.pk}",
            monto=monto,
            empleado=empleado,
            sena_reserva=sena,
        )
    return sena


@transaction.atomic
def resolver_sena_reserva(
    *,
    reserva,
    resolucion,
    usuario=None,
    empleado=None,
    importe_devuelto=None,
    medio_devolucion=None,
    referencia_devolucion=None,
    motivo_resolucion=None,
):
    reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
    if reserva.factura_resultante_id or reserva.estado == "CONVERTIDA":
        raise ValidationError(
            "Una reserva convertida no puede resolver nuevamente su seña."
        )
    if reserva.estado not in {"CANCELADA", "VENCIDA"}:
        raise ValidationError(
            "Sólo una reserva cancelada o vencida puede resolver su seña."
        )

    try:
        sena = SenaReserva.objects.select_for_update().get(reserva=reserva)
    except SenaReserva.DoesNotExist:
        raise ValidationError("La reserva no tiene una seña para resolver.")

    if sena.resolucion == "APLICADA":
        raise ValidationError(
            "La seña ya fue aplicada a una factura y no puede resolverse desde Reservas."
        )
    if sena.resolucion in {"DEVUELTA", "RETENIDA"}:
        raise ValidationError("La seña ya tiene una resolución definitiva.")
    if resolucion not in {"DEVUELTA", "RETENIDA", "PENDIENTE"}:
        raise ValidationError("La resolución de la seña no es válida.")

    motivo_resolucion = (motivo_resolucion or "").strip()
    referencia_devolucion = (referencia_devolucion or "").strip() or None
    usuario_resolucion = usuario or getattr(empleado, "usuario", None)

    if resolucion == "DEVUELTA":
        importe_devuelto = _importe(importe_devuelto)
        if importe_devuelto <= 0:
            raise ValidationError("El importe devuelto debe ser mayor a cero.")
        if importe_devuelto > sena.monto:
            raise ValidationError(
                "El importe devuelto no puede superar el importe recibido."
            )
        if medio_devolucion not in dict(SenaReserva.MEDIOS_DEVOLUCION):
            raise ValidationError("Debe seleccionar un medio de devolución válido.")
        if not motivo_resolucion:
            raise ValidationError("Debe indicar el motivo de la devolución.")
        if medio_devolucion in {"Transferencia", "Tarjeta"} and not referencia_devolucion:
            raise ValidationError(
                "Debe indicar una referencia para la devolución no efectiva."
            )

        if medio_devolucion == "Efectivo":
            movimiento_original = getattr(sena, "movimiento_caja", None)
            if movimiento_original and hasattr(
                movimiento_original, "movimiento_reverso"
            ):
                raise ValidationError(
                    "La devolución en efectivo ya fue registrada."
                )
            registrar_movimiento_caja_automatico(
                tipo="egreso",
                concepto=f"Devolución de seña de reserva #{reserva.pk}",
                monto=importe_devuelto,
                empleado=empleado,
                devolucion_sena_reserva=sena,
                reverso_de=movimiento_original,
            )

        sena.importe_devuelto = importe_devuelto
        sena.medio_devolucion = medio_devolucion
        sena.referencia_devolucion = referencia_devolucion
    else:
        if resolucion == "RETENIDA" and not motivo_resolucion:
            raise ValidationError("Debe indicar el motivo de la retención.")
        sena.importe_devuelto = Decimal("0.00")
        sena.medio_devolucion = None
        sena.referencia_devolucion = None

    sena.resolucion = resolucion
    sena.fecha_resolucion = timezone.now()
    sena.resuelto_por = usuario_resolucion
    sena.motivo_resolucion = motivo_resolucion or None
    sena.save(
        update_fields=[
            "resolucion",
            "importe_devuelto",
            "fecha_resolucion",
            "resuelto_por",
            "motivo_resolucion",
            "medio_devolucion",
            "referencia_devolucion",
            "ultima_modificacion",
        ]
    )
    return sena


@transaction.atomic
def cancelar_reserva(
    reserva,
    motivo,
    *,
    resolucion_sena=None,
    usuario=None,
    empleado=None,
    importe_devuelto=None,
    medio_devolucion=None,
    referencia_devolucion=None,
    motivo_resolucion=None,
):
    reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
    if reserva.estado == "CANCELADA":
        return reserva
    if reserva.estado not in Reserva.ESTADOS_ACTIVOS:
        raise ValidationError("Sólo una reserva activa puede cancelarse.")
    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationError("Debe indicar el motivo de cancelación.")
    tiene_sena = SenaReserva.objects.filter(reserva=reserva).exists()
    if tiene_sena and resolucion_sena not in {
        "DEVUELTA",
        "RETENIDA",
        "PENDIENTE",
    }:
        raise ValidationError(
            "Debe indicar qué ocurrirá con la seña al cancelar la reserva."
        )
    reserva.estado = "CANCELADA"
    reserva.fecha_cancelacion = timezone.now()
    reserva.motivo_cancelacion = motivo
    reserva.save(
        update_fields=[
            "estado",
            "fecha_cancelacion",
            "motivo_cancelacion",
            "ultima_modificacion",
        ]
    )
    if tiene_sena:
        resolver_sena_reserva(
            reserva=reserva,
            resolucion=resolucion_sena,
            usuario=usuario,
            empleado=empleado,
            importe_devuelto=importe_devuelto,
            medio_devolucion=medio_devolucion,
            referencia_devolucion=referencia_devolucion,
            motivo_resolucion=motivo_resolucion,
        )
    return reserva


@transaction.atomic
def vencer_reservas(fecha=None):
    fecha = fecha or timezone.localdate()
    ids = list(
        Reserva.objects.filter(
            estado__in=Reserva.ESTADOS_ACTIVOS, fecha_limite__lt=fecha
        ).values_list("pk", flat=True)
    )
    vencidas = 0
    senas_pendientes = 0
    for reserva_id in ids:
        reserva = Reserva.objects.select_for_update().get(pk=reserva_id)
        if reserva.estado in Reserva.ESTADOS_ACTIVOS and reserva.fecha_limite < fecha:
            reserva.estado = "VENCIDA"
            reserva.save(update_fields=["estado", "ultima_modificacion"])
            vencidas += 1
            try:
                sena = SenaReserva.objects.select_for_update().get(reserva=reserva)
            except SenaReserva.DoesNotExist:
                continue
            if sena.resolucion == "PENDIENTE":
                sena.fecha_resolucion = timezone.now()
                sena.resuelto_por = None
                sena.motivo_resolucion = (
                    "Reserva vencida; seña pendiente de resolución."
                )
                sena.save(
                    update_fields=[
                        "fecha_resolucion",
                        "resuelto_por",
                        "motivo_resolucion",
                        "ultima_modificacion",
                    ]
                )
                senas_pendientes += 1
    return vencidas, senas_pendientes


def _datos_tarjeta_sena(sena):
    if sena.medio != "Tarjeta":
        return None
    return {
        "tipo_tarjeta": sena.tipo_tarjeta,
        "banco_emisor": sena.banco_emisor,
        "marca_tarjeta": sena.marca_tarjeta,
        "cuotas": sena.cuotas,
        "porcentaje_recargo": sena.porcentaje_recargo,
    }


@transaction.atomic
def asociar_producto_recibido(*, reserva, producto):
    reserva = Reserva.objects.select_for_update().get(pk=reserva.pk)
    if reserva.origen not in {"TIENDA_ONLINE", "PREVENTA"}:
        raise ValidationError(
            "Sólo las reservas de tienda online o preventa admiten esta asociación."
        )
    if reserva.estado not in Reserva.ESTADOS_ACTIVOS:
        raise ValidationError(
            "Sólo una reserva pendiente o confirmada puede asociar un producto recibido."
        )
    if reserva.fecha_limite < timezone.localdate():
        raise ValidationError(
            "La reserva está vencida y no puede asociar un producto recibido."
        )
    if reserva.producto_id:
        raise ValidationError(
            "La reserva ya tiene un producto asociado. No se realizó ningún reemplazo."
        )

    producto = Producto.objects.select_for_update().get(pk=producto.pk)
    if not producto.activo:
        raise ValidationError(
            "El producto seleccionado está inactivo y no puede asociarse."
        )

    disponible = stock_disponible_producto(producto)
    if disponible < reserva.cantidad:
        raise ValidationError(
            "El producto seleccionado no tiene disponibilidad suficiente. "
            f"Disponible: {disponible}; requerido: {reserva.cantidad}."
        )

    reserva.producto = producto
    reserva.save(update_fields=["producto", "ultima_modificacion"])
    return reserva


@transaction.atomic
def convertir_reserva(
    reserva,
    *,
    medio_saldo=None,
    referencia_saldo=None,
    datos_tarjeta_saldo=None,
    empleado=None,
    usuario=None,
):
    reserva = (
        Reserva.objects.select_for_update()
        .select_related("cliente", "producto", "factura_resultante")
        .get(pk=reserva.pk)
    )
    if reserva.factura_resultante_id:
        return reserva.factura_resultante, False
    if reserva.estado not in Reserva.ESTADOS_ACTIVOS:
        raise ValidationError("Sólo una reserva pendiente o confirmada puede convertirse.")
    if reserva.fecha_limite < timezone.localdate():
        raise ValidationError(
            "La reserva está vencida. Ejecute el vencimiento antes de continuar."
        )
    if not reserva.producto_id:
        raise ValidationError(
            "La reserva debe asociarse a un producto recibido antes de convertirse."
        )

    producto = Producto.objects.select_for_update().get(pk=reserva.producto_id)
    if not producto.activo:
        raise ValidationError(
            "El producto asociado está inactivo y no puede utilizarse "
            "para convertir la reserva."
        )
    excluir = reserva if reserva.origen == "PRODUCTO_FISICO" else None
    disponible = stock_disponible_producto(producto, excluir_reserva=excluir)
    if disponible < reserva.cantidad:
        if reserva.origen in {"TIENDA_ONLINE", "PREVENTA"}:
            raise ValidationError(
                "El producto online o de preventa debe estar recibido y con stock disponible."
            )
        raise ValidationError(
            f"No hay stock suficiente para convertir la reserva. Disponible: {disponible}."
        )

    sena = getattr(reserva, "sena", None)
    if sena and sena.resolucion != "PENDIENTE":
        raise ValidationError(
            "La seña ya tiene una resolución y no puede aplicarse a una factura."
        )

    subtotal = reserva.subtotal_estimado
    impuestos = reserva.impuestos_estimados
    total = reserva.total_estimado
    comprobante = int(timezone.now().strftime("%y%m%d%H%M%S%f"))
    factura = Factura.objects.create(
        id_cliente=reserva.cliente,
        cliente_nombre_snapshot=reserva.cliente_nombre_snapshot,
        cliente_apellido_snapshot=reserva.cliente_apellido_snapshot,
        cliente_dni_snapshot=reserva.cliente_dni_snapshot,
        cliente_cuit_snapshot=reserva.cliente_cuit_snapshot,
        cliente_email_snapshot=reserva.cliente_email_snapshot,
        cliente_telefono_snapshot=reserva.cliente_telefono_snapshot,
        punto_venta=1,
        nro_comprobante=comprobante,
        subtotal=subtotal,
        impuestos=impuestos,
        total=total,
        estado="emitida",
        tipo="directa",
    )
    FacturaProducto.objects.create(
        id_factura=factura,
        id_producto=producto,
        descripcion=reserva.producto_nombre_snapshot,
        cantidad=reserva.cantidad,
        precio_unitario=reserva.precio_referencia,
    )
    ajustar_stock_producto(
        producto=producto,
        cantidad=reserva.cantidad,
        tipo="venta",
        motivo=f"Conversión de reserva #{reserva.pk}",
        user=getattr(empleado, "usuario", None),
        factura=factura,
        reserva_excluida=excluir,
    )

    monto_sena = sena.monto if sena else Decimal("0.00")
    if sena:
        registrar_pago(
            factura=factura,
            monto=sena.monto,
            medio=sena.medio,
            referencia=f"Seña de reserva #{reserva.pk}"
            + (f" · {sena.referencia}" if sena.referencia else ""),
            empleado=empleado,
            datos_tarjeta=_datos_tarjeta_sena(sena),
            afectar_caja=False,
        )

    saldo = (total - monto_sena).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if saldo > 0:
        if medio_saldo not in dict(Pago.MEDIOS) or medio_saldo == "Otro":
            raise ValidationError("Debe seleccionar un medio válido para pagar el saldo.")
        registrar_pago(
            factura=factura,
            monto=saldo,
            medio=medio_saldo,
            referencia=(referencia_saldo or "").strip()
            or f"Saldo de reserva #{reserva.pk}",
            empleado=empleado,
            datos_tarjeta=datos_tarjeta_saldo,
        )

    factura.refresh_from_db()
    if factura.estado != "pagada":
        raise ValidationError("La conversión debe cancelar completamente la factura.")
    if sena:
        sena.resolucion = "APLICADA"
        sena.importe_devuelto = Decimal("0.00")
        sena.fecha_resolucion = timezone.now()
        sena.resuelto_por = usuario or getattr(empleado, "usuario", None)
        sena.motivo_resolucion = f"Imputada a factura #{factura.pk}."
        sena.medio_devolucion = None
        sena.referencia_devolucion = None
        sena.save(
            update_fields=[
                "resolucion",
                "importe_devuelto",
                "fecha_resolucion",
                "resuelto_por",
                "motivo_resolucion",
                "medio_devolucion",
                "referencia_devolucion",
                "ultima_modificacion",
            ]
        )
    reserva.estado = "CONVERTIDA"
    reserva.factura_resultante = factura
    reserva.fecha_conversion = timezone.now()
    reserva.save(
        update_fields=[
            "estado",
            "factura_resultante",
            "fecha_conversion",
            "ultima_modificacion",
        ]
    )
    return factura, True
