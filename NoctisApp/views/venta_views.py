# ===========================================
# venta_views.py — con control de roles
# ===========================================

from django.shortcuts import render, redirect
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone
from NoctisApp.forms import ClienteVentaForm
from NoctisApp.models import Cliente, Pago, Producto, Reserva
from NoctisApp.services.ventas import crear_venta_directa
from NoctisApp.decorators import role_required


@role_required("Administrador", "Encargado", "Ventas")
def venta_directa(request):
    """
    Registra una venta directa (sin Orden de Trabajo).
    Genera la factura, actualiza el stock, registra el pago
    y el movimiento correspondiente en caja.
    """
    clientes = Cliente.objects.filter(activo=True)
    productos = Producto.objects.filter(activo=True, stock__gt=0)
    for producto in productos:
        producto.precio_js = format(producto.precio_lista, "f")

    cliente_nuevo_form = ClienteVentaForm(prefix="nuevo_cliente")
    contexto = {
        "clientes": clientes,
        "productos": productos,
        "cliente_nuevo_form": cliente_nuevo_form,
        "modalidad_cliente": "registrado",
        "tipos_tarjeta": Pago.TIPOS_TARJETA,
        "bancos_tarjeta": Pago.BANCOS_TARJETA,
        "marcas_tarjeta": Pago.MARCAS_TARJETA,
        "hay_reservas_convertibles": Reserva.objects.filter(
            estado__in=Reserva.ESTADOS_ACTIVOS,
            fecha_limite__gte=timezone.localdate(),
            producto__isnull=False,
        ).exists(),
    }

    if request.method == "POST":
        modalidad_cliente = request.POST.get("modalidad_cliente")
        cliente_id = request.POST.get("cliente")
        productos_ids = request.POST.getlist("producto")
        cantidades = request.POST.getlist("cantidad")
        metodo_pago = request.POST.get("medio_pago")
        datos_tarjeta = {
            "tipo_tarjeta": request.POST.get("tipo_tarjeta"),
            "banco_emisor": request.POST.get("banco_emisor"),
            "marca_tarjeta": request.POST.get("marca_tarjeta"),
            "cuotas": request.POST.get("cuotas"),
            "porcentaje_recargo": request.POST.get("porcentaje_recargo"),
            "referencia": request.POST.get("referencia_tarjeta"),
        }
        cliente_nuevo_form = ClienteVentaForm(
            request.POST, prefix="nuevo_cliente"
        )
        contexto.update(
            {
                "cliente_nuevo_form": cliente_nuevo_form,
                "modalidad_cliente": modalidad_cliente,
                "datos": request.POST,
            }
        )

        if not productos_ids or len(productos_ids) != len(cantidades):
            messages.error(request, "❌ Error en los datos enviados del formulario.")
            return render(request, "ventas/venta_directa.html", contexto)

        crear_cliente = modalidad_cliente == "nuevo"
        if modalidad_cliente == "registrado":
            if not cliente_id:
                messages.error(request, "Debe seleccionar un cliente registrado.")
                return render(request, "ventas/venta_directa.html", contexto)
            try:
                cliente = Cliente.objects.get(pk=cliente_id, activo=True)
            except Cliente.DoesNotExist:
                messages.error(request, "El cliente seleccionado no existe o está inactivo.")
                return render(request, "ventas/venta_directa.html", contexto)
        elif modalidad_cliente == "nuevo":
            if cliente_id:
                cliente_nuevo_form.add_error(
                    None,
                    "No seleccione un cliente registrado cuando la modalidad es Cliente nuevo.",
                )
                return render(request, "ventas/venta_directa.html", contexto)
            if not cliente_nuevo_form.is_valid():
                return render(request, "ventas/venta_directa.html", contexto)
            cliente = cliente_nuevo_form.instance
        else:
            messages.error(request, "Debe elegir una modalidad de cliente válida.")
            return render(request, "ventas/venta_directa.html", contexto)

        try:
            factura = crear_venta_directa(
                cliente=cliente,
                lineas=zip(productos_ids, cantidades),
                medio_pago=metodo_pago,
                empleado=getattr(request.user, "empleado", None),
                datos_tarjeta=datos_tarjeta,
                crear_cliente=crear_cliente,
            )
        except IntegrityError:
            if crear_cliente and (
                Cliente.objects.filter(dni=cliente_nuevo_form.cleaned_data["dni"]).exists()
                or (
                    cliente_nuevo_form.cleaned_data.get("cuit")
                    and Cliente.objects.filter(
                        cuit=cliente_nuevo_form.cleaned_data["cuit"]
                    ).exists()
                )
            ):
                cliente_nuevo_form.add_error(
                    None,
                    "Ya existe un cliente con ese DNI o CUIT. Seleccione Cliente registrado.",
                )
                return render(request, "ventas/venta_directa.html", contexto)
            raise
        except ValidationError as error:
            if crear_cliente:
                cliente_nuevo_form.add_error(None, " ".join(error.messages))
            else:
                messages.error(request, " ".join(error.messages))
            return render(request, "ventas/venta_directa.html", contexto)

        messages.success(request, f"✅ Venta registrada correctamente. Total: ${factura.total:.2f}")
        return redirect("noctis:facturas_list")

    return render(request, "ventas/venta_directa.html", contexto)
