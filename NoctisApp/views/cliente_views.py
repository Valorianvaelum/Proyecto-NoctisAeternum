# ===========================================
# cliente_views.py — Versión revisada y optimizada
# ===========================================

from django.shortcuts import redirect, get_object_or_404
from django.views.generic import ListView, DetailView, CreateView, UpdateView
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.utils.decorators import method_decorator
from NoctisApp.decorators import role_required
from django.urls import reverse_lazy
from django.contrib import messages
from django.db.models import Q
from ..models import Cliente, Dispositivo, OrdenTrabajo, SolicitudServicio
from NoctisApp.forms import ClienteForm



# ==========================
# LISTADO DE CLIENTES
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Soporte"), name="dispatch")
class ClienteListView(LoginRequiredMixin, ListView):
    model = Cliente
    template_name = "clientes/clientes_list.html"
    context_object_name = "clientes"
    ordering = ["apellido", "nombre"]

    def get_queryset(self):
        """Permite buscar clientes por nombre, apellido, DNI o email."""
        q = self.request.GET.get("q", "")
        qs = Cliente.objects.all().order_by("apellido", "nombre")
        if q:
            qs = qs.filter(
                Q(nombre__icontains=q)
                | Q(apellido__icontains=q)
                | Q(dni__icontains=q)
                | Q(email__icontains=q)
            )
        return qs


# ==========================
# CREAR CLIENTE
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Soporte"), name="dispatch")
class ClienteCreateView(LoginRequiredMixin, CreateView):
    model = Cliente
    form_class = ClienteForm
    template_name = "clientes/clientes_form.html"
    success_url = reverse_lazy("noctis:clientes_list")

    def form_valid(self, form):
        messages.success(self.request, "✅ Cliente creado correctamente.")
        return super().form_valid(form)


# ==========================
# EDITAR CLIENTE
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Soporte"), name="dispatch")
class ClienteUpdateView(LoginRequiredMixin, UpdateView):
    model = Cliente
    form_class = ClienteForm
    template_name = "clientes/clientes_form.html"
    success_url = reverse_lazy("noctis:clientes_list")

    def form_valid(self, form):
        messages.success(self.request, "✅ Cliente actualizado correctamente.")
        return super().form_valid(form)


    def dispatch(self, request, *args, **kwargs):
        self.object = self.get_object()
        if not self.object.activo:
            messages.error(request, "⚠️ No se puede modificar un cliente inactivo.")
            return redirect("noctis:clientes_list")
        return super().dispatch(request, *args, **kwargs)

# ==========================
# BAJA Y ALTA DE CLIENTES
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ClienteBajaView(LoginRequiredMixin, UpdateView):
    """Desactiva un cliente (baja lógica)."""
    model = Cliente
    fields = []

    def post(self, request, *args, **kwargs):
        cliente = get_object_or_404(Cliente, pk=kwargs["pk"])
        cliente.activo = False
        cliente.save(update_fields=["activo"])
        messages.warning(request, f"🚫 Cliente '{cliente}' dado de baja correctamente.")
        return redirect("noctis:clientes_list")


@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ClienteAltaView(LoginRequiredMixin, UpdateView):
    """Reactiva un cliente dado de baja."""
    model = Cliente
    fields = []

    def post(self, request, *args, **kwargs):
        cliente = get_object_or_404(Cliente, pk=kwargs["pk"])
        cliente.activo = True
        cliente.save(update_fields=["activo"])
        messages.success(request, f"✅ Cliente '{cliente}' reactivado correctamente.")
        return redirect("noctis:clientes_list")

# ==========================
# DETALLE DE CLIENTE
# ==========================


@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Soporte"), name="dispatch")
class ClienteDetailView(LoginRequiredMixin, DetailView):
    model = Cliente
    template_name = "clientes/clientes_detail.html"
    context_object_name = "cliente"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        cliente = self.object

        # 🔹 Dispositivos relacionados
        context["dispositivos"] = Dispositivo.objects.filter(id_cliente=cliente)

        # 🔹 Órdenes de trabajo
        context["ordenes"] = OrdenTrabajo.objects.filter(id_cliente=cliente).select_related("id_empleado", "id_dispositivo")

        # 🔹 Servicios asociados al cliente (vía solicitudes)
        context["solicitudes_servicio"] = (
            SolicitudServicio.objects
            .filter(cliente=cliente)
            .select_related("servicio", "empleado_asignado")
            .order_by("-fecha_solicitud")
        )

        return context
