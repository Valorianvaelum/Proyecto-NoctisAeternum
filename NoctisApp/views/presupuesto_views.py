from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from NoctisApp.decorators import role_required
from NoctisApp.models import Cliente, Dispositivo, Presupuesto, Producto, Servicio
from NoctisApp.services.presupuestos import aprobar_presupuesto as aprobar_presupuesto_service
from NoctisApp.services.presupuestos import crear_presupuesto


@role_required("Administrador", "Encargado", "Ventas")
def presupuesto_list(request):
    q = request.GET.get("q", "").strip()
    presupuestos = Presupuesto.objects.select_related(
        "id_cliente", "id_dispositivo", "factura_generada"
    ).order_by("-fecha")
    if q:
        presupuestos = presupuestos.filter(
            Q(id_cliente__apellido__icontains=q)
            | Q(id_cliente__nombre__icontains=q)
            | Q(estado__icontains=q)
        )
    return render(
        request, "presupuestos/presupuesto_list.html", {"presupuestos": presupuestos}
    )


@role_required("Administrador", "Encargado", "Ventas")
def presupuesto_create_dinamico(request):
    contexto = {
        "clientes": Cliente.objects.filter(activo=True),
        "dispositivos": Dispositivo.objects.select_related("id_cliente"),
        "productos": Producto.objects.filter(activo=True),
        "servicios": Servicio.objects.filter(activo=True),
        "hoy": date.today().isoformat(),
    }
    if request.method == "POST":
        try:
            cliente = get_object_or_404(Cliente, pk=request.POST.get("cliente"))
            dispositivo_id = request.POST.get("dispositivo")
            dispositivo = (
                get_object_or_404(Dispositivo, pk=dispositivo_id) if dispositivo_id else None
            )
            validez = request.POST.get("validez_hasta")
            presupuesto = crear_presupuesto(
                cliente=cliente,
                dispositivo=dispositivo,
                productos=zip(
                    request.POST.getlist("producto"),
                    request.POST.getlist("cantidad_producto"),
                ),
                servicios=zip(
                    request.POST.getlist("servicio"),
                    request.POST.getlist("cantidad_servicio"),
                ),
                descuento=request.POST.get("descuento"),
                validez_hasta=date.fromisoformat(validez) if validez else None,
            )
        except (ValidationError, ValueError) as error:
            mensajes = getattr(error, "messages", [str(error)])
            contexto["errores"] = mensajes
            contexto["datos"] = request.POST
            return render(request, "presupuestos/presupuesto_dinamico.html", contexto)
        messages.success(request, f"Presupuesto #{presupuesto.pk} creado correctamente.")
        return redirect("noctis:presupuesto_list")
    return render(request, "presupuestos/presupuesto_dinamico.html", contexto)


@require_POST
@role_required("Administrador", "Encargado", "Ventas")
def aprobar_presupuesto(request, pk):
    presupuesto = get_object_or_404(Presupuesto, pk=pk)
    try:
        factura, creada = aprobar_presupuesto_service(presupuesto, user=request.user)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("noctis:presupuesto_list")
    if creada:
        messages.success(
            request, f"Presupuesto aprobado. Se generó la factura #{factura.pk}."
        )
    else:
        messages.info(request, f"El presupuesto ya generó la factura #{factura.pk}.")
    return redirect("noctis:facturas_detail", pk=factura.pk)
