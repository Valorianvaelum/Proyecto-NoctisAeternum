from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from NoctisApp.decorators import role_required
from NoctisApp.forms import (
    ClienteVentaForm,
    ReservaAsociacionProductoForm,
    ReservaCancelacionForm,
    ReservaConversionForm,
    ReservaForm,
    ReservaResolucionSenaForm,
)
from NoctisApp.models import Cliente, Reserva
from NoctisApp.services.productos import stock_disponible_producto
from NoctisApp.services.reservas import (
    asociar_producto_recibido,
    cancelar_reserva,
    convertir_reserva,
    crear_reserva,
    resolver_sena_reserva,
)


ROLES_COMERCIALES = ("Administrador", "Encargado", "Ventas")


def _contexto_formulario(form, cliente_nuevo_form):
    productos = list(form.fields["producto"].queryset)
    for producto in productos:
        producto.precio_js = format(producto.precio_lista, "f")
        producto.stock_disponible = stock_disponible_producto(producto)
    return {
        "form": form,
        "cliente_nuevo_form": cliente_nuevo_form,
        "productos": productos,
    }


@role_required(*ROLES_COMERCIALES)
def reserva_list(request):
    reservas = Reserva.objects.select_related(
        "cliente", "producto", "empleado_creador", "factura_resultante"
    )
    estado = request.GET.get("estado")
    origen = request.GET.get("origen")
    cliente = request.GET.get("cliente")
    vencimiento = request.GET.get("vencimiento")
    if estado in dict(Reserva.ESTADOS):
        reservas = reservas.filter(estado=estado)
    if origen in dict(Reserva.ORIGENES):
        reservas = reservas.filter(origen=origen)
    if cliente:
        reservas = reservas.filter(cliente_id=cliente)
    if vencimiento == "vencidas":
        reservas = reservas.filter(fecha_limite__lt=timezone.localdate())
    elif vencimiento == "vigentes":
        reservas = reservas.filter(fecha_limite__gte=timezone.localdate())
    return render(
        request,
        "reservas/reserva_list.html",
        {
            "reservas": reservas,
            "clientes": Cliente.objects.filter(activo=True),
            "estados": Reserva.ESTADOS,
            "origenes": Reserva.ORIGENES,
            "filtros": request.GET,
        },
    )


@role_required(*ROLES_COMERCIALES)
def reserva_create(request):
    form = ReservaForm(request.POST or None)
    cliente_nuevo_form = ClienteVentaForm(
        request.POST or None, prefix="nuevo_cliente"
    )
    if request.method == "POST" and form.is_valid():
        crear_cliente = form.cleaned_data["modalidad_cliente"] == "nuevo"
        if crear_cliente:
            if not cliente_nuevo_form.is_valid():
                return render(
                    request,
                    "reservas/reserva_form.html",
                    _contexto_formulario(form, cliente_nuevo_form),
                )
            cliente = cliente_nuevo_form.instance
        else:
            cliente = form.cleaned_data["cliente"]
        try:
            reserva = crear_reserva(
                cliente=cliente,
                crear_cliente=crear_cliente,
                producto=form.cleaned_data.get("producto"),
                producto_descripcion=form.cleaned_data.get(
                    "producto_nombre_snapshot"
                ),
                origen=form.cleaned_data["origen"],
                cantidad=form.cleaned_data["cantidad"],
                precio_referencia=form.cleaned_data["precio_referencia"],
                fecha_limite=form.cleaned_data["fecha_limite"],
                observaciones=form.cleaned_data.get("observaciones"),
                empleado=getattr(request.user, "empleado", None),
                datos_sena=form.datos_sena(),
            )
        except IntegrityError:
            if crear_cliente:
                cliente_nuevo_form.add_error(
                    None,
                    "Ya existe un cliente con ese DNI o CUIT. Seleccione Cliente registrado.",
                )
                return render(
                    request,
                    "reservas/reserva_form.html",
                    _contexto_formulario(form, cliente_nuevo_form),
                )
            raise
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(request, f"Reserva #{reserva.pk} creada correctamente.")
            return redirect("noctis:reservas_detail", pk=reserva.pk)
    return render(
        request,
        "reservas/reserva_form.html",
        _contexto_formulario(form, cliente_nuevo_form),
    )


def _render_detalle(request, reserva, **contexto_extra):
    sena = getattr(reserva, "sena", None)
    producto_disponible = None
    if reserva.producto_id:
        excluir_reserva = reserva if reserva.origen == "PRODUCTO_FISICO" else None
        producto_disponible = stock_disponible_producto(
            reserva.producto,
            excluir_reserva=excluir_reserva,
        )
    puede_asociar_producto = (
        reserva.origen in {"TIENDA_ONLINE", "PREVENTA"}
        and reserva.estado in Reserva.ESTADOS_ACTIVOS
        and reserva.fecha_limite >= timezone.localdate()
        and not reserva.producto_id
    )
    producto_listo_conversion = (
        reserva.estado in Reserva.ESTADOS_ACTIVOS
        and reserva.fecha_limite >= timezone.localdate()
        and reserva.producto_id
        and reserva.producto.activo
        and producto_disponible >= reserva.cantidad
    )
    contexto = {
        "reserva": reserva,
        "asociacion_form": ReservaAsociacionProductoForm(reserva=reserva),
        "cancelacion_form": ReservaCancelacionForm(reserva=reserva),
        "conversion_form": ReservaConversionForm(reserva=reserva),
        "resolucion_sena_form": ReservaResolucionSenaForm(reserva=reserva),
        "producto_asociado_disponible": producto_disponible,
        "producto_listo_conversion": producto_listo_conversion,
        "puede_asociar_producto": puede_asociar_producto,
        "puede_resolver_sena": (
            sena
            and sena.resolucion == "PENDIENTE"
            and reserva.estado in {"CANCELADA", "VENCIDA"}
        ),
    }
    contexto.update(contexto_extra)
    return render(request, "reservas/reserva_detail.html", contexto)


@role_required(*ROLES_COMERCIALES)
def reserva_detail(request, pk):
    reserva = get_object_or_404(
        Reserva.objects.select_related(
            "cliente",
            "producto",
            "empleado_creador",
            "factura_resultante",
            "sena",
            "sena__resuelto_por",
        ),
        pk=pk,
    )
    return _render_detalle(request, reserva)


@role_required("Administrador", "Encargado")
@require_POST
def reserva_cancelar(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk)
    form = ReservaCancelacionForm(request.POST, reserva=reserva)
    if form.is_valid():
        try:
            cancelar_reserva(
                reserva,
                form.cleaned_data["motivo"],
                resolucion_sena=form.cleaned_data.get("resolucion_sena"),
                usuario=request.user,
                empleado=getattr(request.user, "empleado", None),
                importe_devuelto=form.cleaned_data.get("importe_devuelto"),
                medio_devolucion=form.cleaned_data.get("medio_devolucion"),
                referencia_devolucion=form.cleaned_data.get(
                    "referencia_devolucion"
                ),
                motivo_resolucion=form.cleaned_data.get("motivo_resolucion"),
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(
                request,
                "Reserva cancelada y tratamiento de seña registrado.",
            )
            return redirect("noctis:reservas_detail", pk=pk)
    reserva.refresh_from_db()
    return _render_detalle(request, reserva, cancelacion_form=form)


@role_required("Administrador", "Encargado")
@require_POST
def reserva_resolver_sena(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk)
    form = ReservaResolucionSenaForm(request.POST, reserva=reserva)
    if form.is_valid():
        try:
            resolver_sena_reserva(
                reserva=reserva,
                resolucion=form.cleaned_data["resolucion_sena"],
                usuario=request.user,
                empleado=getattr(request.user, "empleado", None),
                importe_devuelto=form.cleaned_data.get("importe_devuelto"),
                medio_devolucion=form.cleaned_data.get("medio_devolucion"),
                referencia_devolucion=form.cleaned_data.get(
                    "referencia_devolucion"
                ),
                motivo_resolucion=form.cleaned_data.get("motivo_resolucion"),
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(request, "Resolución de seña registrada correctamente.")
            return redirect("noctis:reservas_detail", pk=pk)
    reserva.refresh_from_db()
    return _render_detalle(request, reserva, resolucion_sena_form=form)


@role_required(*ROLES_COMERCIALES)
@require_POST
def reserva_asociar_producto(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk)
    form = ReservaAsociacionProductoForm(request.POST, reserva=reserva)
    if form.is_valid():
        try:
            asociar_producto_recibido(
                reserva=reserva,
                producto=form.cleaned_data["producto"],
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(
                request,
                "Producto recibido asociado correctamente. Ya puede convertir la reserva.",
            )
            return redirect("noctis:reservas_detail", pk=pk)
    reserva.refresh_from_db()
    return _render_detalle(request, reserva, asociacion_form=form)


@role_required(*ROLES_COMERCIALES)
@require_POST
def reserva_convertir(request, pk):
    reserva = get_object_or_404(Reserva, pk=pk)
    form = ReservaConversionForm(request.POST, reserva=reserva)
    if form.is_valid():
        try:
            factura, creada = convertir_reserva(
                reserva,
                medio_saldo=form.cleaned_data.get("medio_saldo"),
                referencia_saldo=form.cleaned_data.get("referencia_saldo"),
                datos_tarjeta_saldo=form.datos_tarjeta(),
                empleado=getattr(request.user, "empleado", None),
                usuario=request.user,
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            if creada:
                messages.success(request, "Reserva convertida y factura pagada correctamente.")
            else:
                messages.info(request, "La reserva ya estaba convertida; no se duplicó la factura.")
            return redirect("noctis:facturas_detail", pk=factura.pk)
    reserva.refresh_from_db()
    return _render_detalle(request, reserva, conversion_form=form)
