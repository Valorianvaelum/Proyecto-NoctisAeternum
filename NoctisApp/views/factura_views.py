# ===========================================
# factura_views.py — con control de roles
# ===========================================

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.urls import reverse_lazy
from django.utils import timezone
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.utils.decorators import method_decorator
from django.core.exceptions import ValidationError
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.units import inch

from NoctisApp.models import Factura, OrdenTrabajo, SolicitudServicio
from NoctisApp.forms import FacturaForm, PagoForm
from NoctisApp.decorators import role_required  # ✅ Sistema de roles
from NoctisApp.services.facturas import crear_factura_servicio
from NoctisApp.services.finanzas import anular_factura, registrar_pago

# ==========================
# DETALLE DE FACTURA
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas"), name="dispatch")
class FacturaDetailView(LoginRequiredMixin, DetailView):
    model = Factura
    template_name = "facturas/facturas_detail.html"
    context_object_name = "factura"


# ==========================
# CREAR FACTURA
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas"), name="dispatch")
class FacturaCreateView(LoginRequiredMixin, CreateView):
    model = Factura
    form_class = FacturaForm
    template_name = "facturas/facturas_form.html"
    success_url = reverse_lazy("noctis:facturas_list")

    def get_form(self, form_class=None):
        from NoctisApp.models import OrdenTrabajo, SolicitudServicio
        form = super().get_form(form_class)

        cliente_id = self.request.GET.get("cliente_id") or self.request.POST.get("id_cliente")

        if cliente_id:
            form.fields["id_ot"].queryset = OrdenTrabajo.objects.filter(
                id_cliente_id=cliente_id, estado__in=["Finalizada", "Entregada"]
            ).exclude(facturas__estado__in=["emitida", "pendiente", "pagada"])
            form.fields["id_solicitud"].queryset = SolicitudServicio.objects.filter(
                cliente_id=cliente_id, estado__iexact="Finalizado"
        )
        else:
            form.fields["id_ot"].queryset = OrdenTrabajo.objects.none()
            form.fields["id_solicitud"].queryset = SolicitudServicio.objects.none()

        return form


    def form_valid(self, form):
        try:
            factura = crear_factura_servicio(
                cliente=form.cleaned_data["id_cliente"],
                ot=form.cleaned_data.get("id_ot"),
                solicitud=form.cleaned_data.get("id_solicitud"),
                punto_venta=form.cleaned_data["punto_venta"],
                nro_comprobante=form.cleaned_data["nro_comprobante"],
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
            return self.form_invalid(form)

        messages.success(self.request, "✅ Factura creada correctamente.")
        return redirect(self.success_url)






# ==========================
# ACTUALIZAR FACTURA
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class FacturaUpdateView(LoginRequiredMixin, UpdateView):
    model = Factura
    form_class = FacturaForm
    template_name = "facturas/facturas_form.html"
    success_url = reverse_lazy("noctis:facturas_list")

    def form_valid(self, form):
        messages.error(self.request, "Las facturas emitidas no se editan; deben anularse y emitirse nuevamente.")
        return redirect(self.success_url)


# ==========================
# ELIMINAR FACTURA
# ==========================
@method_decorator(role_required("Administrador"), name="dispatch")
class FacturaDeleteView(LoginRequiredMixin, DeleteView):
    model = Factura
    template_name = "facturas/facturas_confirm_delete.html"
    success_url = reverse_lazy("noctis:facturas_list")

    def post(self, request, *args, **kwargs):
        try:
            anular_factura(
                self.get_object(), empleado=getattr(request.user, "empleado", None)
            )
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            messages.success(request, "Factura anulada y movimientos revertidos correctamente.")
        return redirect(self.success_url)


@role_required("Administrador", "Encargado", "Ventas")
def registrar_pago_factura(request, pk):
    factura = get_object_or_404(Factura, pk=pk)
    if factura.estado == "anulada":
        messages.error(request, "No se puede cobrar una factura anulada.")
        return redirect("noctis:facturas_detail", pk=pk)

    if request.method == "POST":
        form = PagoForm(request.POST)
        if form.is_valid():
            try:
                registrar_pago(
                    factura=factura,
                    monto=form.cleaned_data["monto"],
                    medio=form.cleaned_data["medio"],
                    referencia=form.cleaned_data.get("referencia"),
                    empleado=getattr(request.user, "empleado", None),
                    datos_tarjeta={
                        "tipo_tarjeta": form.cleaned_data.get("tipo_tarjeta"),
                        "banco_emisor": form.cleaned_data.get("banco_emisor"),
                        "marca_tarjeta": form.cleaned_data.get("marca_tarjeta"),
                        "cuotas": form.cleaned_data.get("cuotas"),
                        "porcentaje_recargo": form.cleaned_data.get("porcentaje_recargo"),
                    },
                )
            except ValidationError as error:
                form.add_error(None, " ".join(error.messages))
            else:
                messages.success(request, "Pago registrado correctamente.")
                return redirect("noctis:facturas_detail", pk=pk)
    else:
        form = PagoForm(initial={"monto": factura.saldo_pendiente})

    return render(request, "facturas/factura_pago_form.html", {"factura": factura, "form": form})


# ==========================
# EXPORTAR FACTURA A PDF
# ==========================
@role_required("Administrador", "Encargado", "Ventas")
def factura_pdf(request, pk):
    factura = get_object_or_404(
        Factura.objects.prefetch_related(
            "items_producto__id_producto", "items_servicio", "pagos"
        ),
        pk=pk,
    )
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename=\"Factura_{factura.id_factura}.pdf\"'

    p = canvas.Canvas(response, pagesize=letter)
    width, height = letter
    fecha_emision = timezone.localtime(factura.fecha)

    # ENCABEZADO
    p.setFont("Helvetica-Bold", 16)
    p.drawString(1 * inch, height - 1 * inch, "Noctis Aeternum - Comprobante de venta")
    p.setFont("Helvetica", 10)
    p.drawString(
        1 * inch,
        height - 1.2 * inch,
        f"Fecha de emisión: {fecha_emision.strftime('%d/%m/%Y %H:%M')}",
    )
    p.line(1 * inch, height - 1.35 * inch, 7.5 * inch, height - 1.35 * inch)
    y = height - 1.6 * inch

    # DATOS PRINCIPALES
    p.setFont("Helvetica-Bold", 12)
    p.drawString(1 * inch, y, f"Factura #{factura.punto_venta:04d}-{factura.nro_comprobante}")
    y -= 0.3 * inch
    p.setFont("Helvetica", 10)
    p.drawString(
        1 * inch,
        y,
        f"Cliente: {factura.cliente_apellido_comprobante}, {factura.cliente_nombre_comprobante}",
    )
    y -= 0.2 * inch
    identificacion = f"DNI: {factura.cliente_dni_comprobante}"
    if factura.cliente_cuit_comprobante:
        identificacion += f" · CUIT: {factura.cliente_cuit_comprobante}"
    p.drawString(1 * inch, y, identificacion)
    y -= 0.2 * inch
    p.drawString(1 * inch, y, f"Estado: {factura.estado}")
    y -= 0.4 * inch

    # ÍTEMS
    p.setFont("Helvetica-Bold", 12)
    p.drawString(1 * inch, y, "Detalle de ítems:")
    y -= 0.3 * inch
    p.setFont("Helvetica", 10)

    for item in factura.items_producto.all():
        descripcion = item.descripcion or item.id_producto.nombre
        p.drawString(
            1 * inch,
            y,
            f"- {descripcion} x{item.cantidad:g} · ${item.precio_unitario:.2f} c/u · ${item.subtotal:.2f}",
        )
        y -= 0.2 * inch
        if y < 1 * inch:
            p.showPage()
            y = height - 1.6 * inch

    for serv in factura.items_servicio.all():
        p.drawString(1 * inch, y, f"- {serv.descripcion} (${serv.subtotal:.2f})")
        y -= 0.2 * inch
        if y < 1 * inch:
            p.showPage()
            y = height - 1.6 * inch

    # TOTALES
    y -= 0.2 * inch
    p.line(1 * inch, y, 7.5 * inch, y)
    y -= 0.3 * inch
    p.setFont("Helvetica", 10)
    p.drawRightString(7.4 * inch, y, f"Subtotal: ${factura.subtotal:,.2f}")
    y -= 0.2 * inch
    if factura.descuento:
        p.drawRightString(7.4 * inch, y, f"Descuento: -${factura.descuento:,.2f}")
        y -= 0.2 * inch
    p.drawRightString(7.4 * inch, y, f"IVA (21%): ${factura.impuestos:,.2f}")
    y -= 0.3 * inch
    p.setFont("Helvetica-Bold", 12)
    p.drawRightString(7.4 * inch, y, f"TOTAL: ${factura.total:,.2f}")

    y -= 0.4 * inch
    p.setFont("Helvetica-Bold", 11)
    p.drawString(1 * inch, y, "Pagos:")
    y -= 0.25 * inch
    p.setFont("Helvetica", 9)
    for pago in factura.pagos.all():
        if pago.medio == "Tarjeta" and pago.tiene_datos_tarjeta:
            detalle_principal = (
                f"Tarjeta {pago.get_tipo_tarjeta_display()} · "
                f"{pago.get_banco_emisor_display()} · {pago.get_marca_tarjeta_display()}"
            )
            detalle_importes = (
                f"{pago.cuotas} cuota(s) · recargo {pago.porcentaje_recargo:.2f}% · "
                f"total cobrado ${pago.total_cobrado:.2f}"
            )
            p.drawString(1 * inch, y, f"- {detalle_principal}")
            y -= 0.18 * inch
            p.drawString(1.15 * inch, y, detalle_importes)
            if pago.referencia:
                y -= 0.18 * inch
                p.drawString(1.15 * inch, y, f"Referencia: {pago.referencia}")
        else:
            p.drawString(1 * inch, y, f"- {pago.medio} · ${pago.monto:.2f}")
        y -= 0.2 * inch

    # PIE DE PÁGINA
    p.setFont("Helvetica-Oblique", 9)
    p.drawString(1 * inch, 0.7 * inch, "Noctis Aeternum - Gestión Integral de Servicios Tecnológicos")
    p.drawString(1 * inch, 0.5 * inch, "Comprobante generado automáticamente por el sistema Noctis")

    p.showPage()
    p.save()
    return response


@role_required("Administrador", "Encargado", "Ventas")
def obtener_ordenes_por_cliente(request):


    cliente_id = request.GET.get("cliente_id")
    if not cliente_id:
        return JsonResponse({"error": "Falta el parámetro cliente_id"}, status=400)

    ordenes = (
        OrdenTrabajo.objects
        .filter(id_cliente_id=cliente_id)
        .values("id_ot", "diagnostico")
    )

    # ✅ Texto descriptivo
    data = [
        {"id_ot": o["id_ot"], "descripcion": f"OT#{o['id_ot']} - {o['diagnostico']}"}
        for o in ordenes
    ]

    return JsonResponse(data, safe=False)


@role_required("Administrador", "Encargado", "Ventas")
def solicitudes_cliente(request):
    """Devuelve las solicitudes FINALIZADAS del cliente seleccionado."""
    cliente_id = request.GET.get("cliente_id")
    solicitudes = []

    if cliente_id:
        solicitudes_qs = SolicitudServicio.objects.filter(
            cliente_id=cliente_id,
            estado__iexact="Finalizado"
        ).select_related("servicio")

        for s in solicitudes_qs:
            descripcion = "-"
            if s.observaciones:
                descripcion = s.observaciones
            elif hasattr(s, "servicio") and getattr(s.servicio, "nombre", None):
                descripcion = s.servicio.nombre

            solicitudes.append({
                "id_solicitud": s.id_solicitud,
                "descripcion": descripcion
            })

    return JsonResponse(solicitudes, safe=False)

@method_decorator(role_required("Administrador", "Encargado", "Ventas"), name="dispatch")
class FacturaListView(LoginRequiredMixin, ListView):
    model = Factura
    template_name = "facturas/facturas_list.html"
    context_object_name = "facturas"
    ordering = ["-fecha"]
    paginate_by = 20

    def get_queryset(self):
        qs = super().get_queryset().select_related(
            "id_ot", "id_solicitud", "id_presupuesto", "id_cliente"
        )
        for f in qs:
            if f.id_ot:
                f.origen = f"Orden #{f.id_ot.id_ot} - {f.id_ot.diagnostico or 'Sin diagnóstico'}"
            elif f.id_solicitud:
                desc = f.id_solicitud.servicio.nombre if f.id_solicitud.servicio else "Servicio"
                f.origen = f"Servicio: {desc}"
            elif f.id_presupuesto:
                f.origen = f"Presupuesto #{f.id_presupuesto_id}"
            else:
                f.origen = "Factura directa"
        return qs
