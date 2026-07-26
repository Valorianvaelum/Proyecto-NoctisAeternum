# ===========================================
# inventario_views.py — Versión revisada y optimizada
# ===========================================

from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, FormView
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.utils.decorators import method_decorator
from NoctisApp.decorators import role_required
from NoctisApp.models import Insumo
from NoctisApp.forms import (
    ClienteForm, EmpleadoForm, ProductoForm, ServicioForm,
    SolicitudServicioForm, DispositivoForm, OrdenTrabajoForm,
    FacturaForm, CajaForm, MovimientoCajaForm, ReabrirCajaForm,
    InsumoForm, MovimientoInsumoForm, UsoInsumoOTForm, ProveedorForm
)

from NoctisApp.services.stock import registrar_entrada, registrar_salida


# ==========================
# LISTADO DE INSUMOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class InsumoListView(LoginRequiredMixin, ListView):
    model = Insumo
    template_name = "inventario/insumo_list.html"
    context_object_name = "insumos"
    paginate_by = 20
    ordering = ["nombre"]

    def get_queryset(self):
        """Permite buscar insumos por sus datos descriptivos."""
        q = self.request.GET.get("q", "")
        qs = super().get_queryset().order_by("nombre")
        if q:
            qs = qs.filter(
                Q(nombre__icontains=q)
                | Q(categoria__icontains=q)
                | Q(proveedor__icontains=q)
                | Q(descripcion__icontains=q)
            )
        return qs


# ==========================
# CREAR INSUMO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class InsumoCreateView(LoginRequiredMixin, CreateView):
    model = Insumo
    form_class = InsumoForm
    template_name = "inventario/insumo_form.html"
    success_url = reverse_lazy("noctis:insumo_list")

    def form_valid(self, form):
        messages.success(self.request, "📦 Insumo agregado correctamente.")
        return super().form_valid(form)


# ==========================
# EDITAR INSUMO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class InsumoUpdateView(LoginRequiredMixin, UpdateView):
    model = Insumo
    form_class = InsumoForm
    template_name = "inventario/insumo_form.html"
    success_url = reverse_lazy("noctis:insumo_list")

    def form_valid(self, form):
        messages.success(self.request, "🔧 Insumo actualizado correctamente.")
        return super().form_valid(form)


# ==========================
# ELIMINAR INSUMO
# ==========================
@method_decorator(role_required("Administrador"), name="dispatch")
class InsumoDeleteView(LoginRequiredMixin, DeleteView):
    model = Insumo
    template_name = "inventario/insumo_confirm_delete.html"
    success_url = reverse_lazy("noctis:insumo_list")

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        self.object.activo = False
        self.object.save(update_fields=["activo", "ultima_modificacion"])
        messages.success(request, "Insumo desactivado correctamente.")
        return redirect(self.success_url)


# ==========================
# MOVIMIENTOS DE INSUMOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class MovimientoCreateView(LoginRequiredMixin, FormView):
    """Permite registrar entradas y salidas manuales de insumos."""
    form_class = MovimientoInsumoForm
    template_name = "inventario/movimiento_form.html"
    success_url = reverse_lazy("noctis:insumo_list")

    def get_form(self, *args, **kwargs):
        """Filtra solo insumos activos y los ordena alfabéticamente."""
        form = super().get_form(*args, **kwargs)
        form.fields["insumo"].queryset = Insumo.objects.filter(activo=True).order_by("nombre")
        return form

    def form_valid(self, form):
        insumo = form.cleaned_data["insumo"]
        tipo = form.cleaned_data["tipo"]
        cantidad = form.cleaned_data["cantidad"]
        motivo = form.cleaned_data.get("motivo") or ""
        ot = form.cleaned_data.get("orden_trabajo")
        user = self.request.user if self.request.user.is_authenticated else None

        try:
            if tipo == "entrada":
                registrar_entrada(insumo, cantidad, motivo, user=user)
                messages.success(self.request, f"✅ Entrada registrada: {insumo} x{cantidad}")
            else:
                registrar_salida(insumo, cantidad, motivo, user=user, orden_trabajo=ot)
                messages.success(self.request, f"📤 Salida registrada: {insumo} x{cantidad}")
        except (ValueError, ValidationError) as e:
            form.add_error(None, e)
            messages.error(self.request, "No se pudo registrar el movimiento de stock.")
            return super().form_invalid(form)
        except Exception as e:
            messages.error(self.request, f"❌ Error inesperado: {str(e)}")
            return super().form_invalid(form)

        return super().form_valid(form)
