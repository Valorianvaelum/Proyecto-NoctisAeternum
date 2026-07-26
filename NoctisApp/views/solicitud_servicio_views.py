from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from NoctisApp.decorators import role_required
from NoctisApp.forms import SolicitudServicioForm
from NoctisApp.models import SolicitudServicio
from NoctisApp.services.operaciones import convertir_solicitud_en_ot


roles_soporte = role_required("Administrador", "Encargado", "Técnico", "Soporte")


@method_decorator(roles_soporte, name="dispatch")
class SolicitudServicioListView(LoginRequiredMixin, ListView):
    model = SolicitudServicio
    template_name = "solicitudes/solicitudes_list.html"
    context_object_name = "solicitudes"
    paginate_by = 20

    def get_queryset(self):
        q = self.request.GET.get("q", "").strip()
        qs = SolicitudServicio.objects.select_related(
            "cliente", "dispositivo", "servicio", "empleado_asignado", "orden_trabajo_generada"
        ).order_by("-fecha_solicitud")
        if q:
            qs = qs.filter(
                Q(cliente__apellido__icontains=q)
                | Q(cliente__nombre__icontains=q)
                | Q(servicio__nombre__icontains=q)
                | Q(estado__icontains=q)
            )
        return qs


@method_decorator(roles_soporte, name="dispatch")
class SolicitudServicioCreateView(LoginRequiredMixin, CreateView):
    model = SolicitudServicio
    form_class = SolicitudServicioForm
    template_name = "solicitudes/solicitudes_form.html"
    success_url = reverse_lazy("noctis:solicitudes_list")

    def form_valid(self, form):
        messages.success(self.request, "Solicitud creada correctamente.")
        return super().form_valid(form)


@method_decorator(roles_soporte, name="dispatch")
class SolicitudServicioUpdateView(LoginRequiredMixin, UpdateView):
    model = SolicitudServicio
    form_class = SolicitudServicioForm
    template_name = "solicitudes/solicitudes_form.html"
    success_url = reverse_lazy("noctis:solicitudes_list")

    def dispatch(self, request, *args, **kwargs):
        solicitud = self.get_object()
        if hasattr(solicitud, "orden_trabajo_generada"):
            messages.error(request, "La solicitud ya generó una OT y no puede editarse.")
            return redirect(self.success_url)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        messages.success(self.request, "Solicitud actualizada correctamente.")
        return super().form_valid(form)


@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class SolicitudServicioDeleteView(LoginRequiredMixin, DeleteView):
    model = SolicitudServicio
    template_name = "solicitudes/solicitudes_confirm_delete.html"
    success_url = reverse_lazy("noctis:solicitudes_list")

    def post(self, request, *args, **kwargs):
        solicitud = self.get_object()
        if hasattr(solicitud, "orden_trabajo_generada") or solicitud.facturas.exists():
            messages.error(request, "No puede eliminarse una solicitud con OT o factura asociada.")
            return redirect(self.success_url)
        messages.success(request, "Solicitud eliminada correctamente.")
        return super().post(request, *args, **kwargs)


@require_POST
@role_required("Administrador", "Encargado", "Técnico", "Soporte")
def generar_ot_desde_solicitud(request, pk):
    solicitud = SolicitudServicio.objects.filter(pk=pk).first()
    if not solicitud:
        messages.error(request, "La solicitud indicada no existe.")
        return redirect("noctis:solicitudes_list")
    try:
        orden, creada = convertir_solicitud_en_ot(solicitud)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("noctis:solicitudes_list")
    if creada:
        messages.success(request, f"Se generó la OT #{orden.pk} desde la solicitud.")
    else:
        messages.info(request, f"La solicitud ya estaba vinculada a la OT #{orden.pk}.")
    return redirect("noctis:ordenes_detail", pk=orden.pk)
