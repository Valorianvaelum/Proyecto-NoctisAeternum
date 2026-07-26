# ===========================================
# servicio_views.py — Versión mejorada con baja lógica
# ===========================================

from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView
from NoctisApp.models import Servicio
from NoctisApp.forms import (
    ClienteForm, EmpleadoForm, ProductoForm, ServicioForm,
    SolicitudServicioForm, DispositivoForm, OrdenTrabajoForm,
    FacturaForm, CajaForm, MovimientoCajaForm, ReabrirCajaForm,
    InsumoForm, MovimientoInsumoForm, UsoInsumoOTForm, ProveedorForm
)

from django.shortcuts import redirect
from django.db.models import Q
from django.utils.decorators import method_decorator
from NoctisApp.decorators import role_required


# ==========================
# LISTADO DE SERVICIOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Técnico", "Soporte"), name="dispatch")
class ServicioListView(LoginRequiredMixin, ListView):
    model = Servicio
    template_name = "servicios/servicios_list.html"
    context_object_name = "servicios"
    paginate_by = 20
    ordering = ["nombre"]

    def get_queryset(self):
        """Filtra solo los servicios activos y permite búsqueda."""
        q = self.request.GET.get("q", "")
        qs = Servicio.objects.filter(activo=True).order_by("nombre")
        if q:
            qs = qs.filter(Q(nombre__icontains=q) | Q(descripcion__icontains=q))
        return qs


# ==========================
# DETALLE DE SERVICIO
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Técnico", "Soporte"), name="dispatch")
class ServicioDetailView(LoginRequiredMixin, DetailView):
    model = Servicio
    template_name = "servicios/servicios_detail.html"
    context_object_name = "servicio"


# ==========================
# CREAR SERVICIO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ServicioCreateView(LoginRequiredMixin, CreateView):
    model = Servicio
    form_class = ServicioForm
    template_name = "servicios/servicios_form.html"
    success_url = reverse_lazy("noctis:servicios_list")

    def form_valid(self, form):
        servicio = form.save(commit=False)
        if servicio.precio_base <= 0:
            messages.error(self.request, "❌ El precio base debe ser mayor que 0.")
            return redirect("noctis:servicios_list")

        servicio.activo = True
        servicio.save()
        messages.success(self.request, "✅ Servicio creado correctamente.")
        return redirect(self.success_url)


# ==========================
# EDITAR SERVICIO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ServicioUpdateView(LoginRequiredMixin, UpdateView):
    model = Servicio
    form_class = ServicioForm
    template_name = "servicios/servicios_form.html"
    success_url = reverse_lazy("noctis:servicios_list")

    def form_valid(self, form):
        servicio = form.save(commit=False)
        if servicio.precio_base <= 0:
            messages.error(self.request, "❌ El precio base debe ser mayor que 0.")
            return redirect("noctis:servicios_list")

        servicio.save()
        messages.success(self.request, "🔧 Servicio actualizado correctamente.")
        return redirect(self.success_url)


# ==========================
# BAJA LÓGICA DE SERVICIO
# ==========================
@method_decorator(role_required("Administrador"), name="dispatch")
class ServicioDeleteView(LoginRequiredMixin, DetailView):
    model = Servicio
    template_name = "servicios/servicios_confirm_delete.html"
    success_url = reverse_lazy("noctis:servicios_list")

    def post(self, request, *args, **kwargs):
        servicio = self.get_object()
        servicio.activo = False
        servicio.save()
        messages.success(request, f"🗑️ Servicio '{servicio.nombre}' desactivado correctamente.")
        return redirect(self.success_url)
