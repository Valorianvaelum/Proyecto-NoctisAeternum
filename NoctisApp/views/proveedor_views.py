# ===========================================
# proveedor_views.py — con control de roles
# ===========================================

from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils.decorators import method_decorator
from django.db.models import Q

from NoctisApp.models import Proveedor
from NoctisApp.forms import ProveedorForm
from NoctisApp.decorators import role_required
from django.views.decorators.http import require_POST


# ==========================
# LISTADO DE PROVEEDORES
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas"), name="dispatch")
class ProveedorListView(LoginRequiredMixin, ListView):
    model = Proveedor
    template_name = "proveedores/proveedor_list.html"
    context_object_name = "proveedores"
    ordering = ["razon_social"]

    def get_queryset(self):
        q = self.request.GET.get("q", "")
        qs = Proveedor.objects.all().order_by("razon_social")
        if q:
            qs = qs.filter(
                Q(razon_social__icontains=q)
                | Q(cuit__icontains=q)
                | Q(email__icontains=q)
            )
        return qs


# ==========================
# CREAR PROVEEDOR
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ProveedorCreateView(LoginRequiredMixin, CreateView):
    model = Proveedor
    form_class = ProveedorForm
    template_name = "proveedores/proveedor_form.html"
    success_url = reverse_lazy("noctis:proveedor_list")

    def form_valid(self, form):
        messages.success(self.request, "✅ Proveedor registrado correctamente.")
        return super().form_valid(form)


# ==========================
# EDITAR PROVEEDOR
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ProveedorUpdateView(LoginRequiredMixin, UpdateView):
    model = Proveedor
    form_class = ProveedorForm
    template_name = "proveedores/proveedor_form.html"
    success_url = reverse_lazy("noctis:proveedor_list")

    def form_valid(self, form):
        messages.success(self.request, "✏️ Datos del proveedor actualizados correctamente.")
        return super().form_valid(form)


# ==========================
# CAMBIAR ESTADO (ALTA / BAJA)
# ==========================
@require_POST
@role_required("Administrador")
def cambiar_estado_proveedor(request, pk):
    """Alterna el estado activo/inactivo de un proveedor."""
    proveedor = get_object_or_404(Proveedor, pk=pk)
    proveedor.activo = not proveedor.activo
    proveedor.save(update_fields=["activo"])

    if proveedor.activo:
        messages.success(request, f"✅ El proveedor '{proveedor.razon_social}' ha sido activado.")
    else:
        messages.warning(request, f"🚫 El proveedor '{proveedor.razon_social}' ha sido dado de baja.")

    return redirect("noctis:proveedor_list")
