# ===========================================
# dispositivo_views.py — Versión revisada y optimizada
# ===========================================

from django.shortcuts import redirect
from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, CreateView, UpdateView, DeleteView
from django.utils.decorators import method_decorator
from NoctisApp.decorators import role_required
from NoctisApp.models import Dispositivo
from NoctisApp.forms import (
    ClienteForm, EmpleadoForm, ProductoForm, ServicioForm,
    SolicitudServicioForm, DispositivoForm, OrdenTrabajoForm,
    FacturaForm, CajaForm, MovimientoCajaForm, ReabrirCajaForm,
    InsumoForm, MovimientoInsumoForm, UsoInsumoOTForm, ProveedorForm
)



# ==========================
# LISTADO DE DISPOSITIVOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class DispositivoListView(LoginRequiredMixin, ListView):
    model = Dispositivo
    template_name = "dispositivos/dispositivos_list.html"
    context_object_name = "dispositivos"
    ordering = ["nombre_dispositivo"]

    def get_queryset(self):
        """Permite buscar dispositivos por nombre, marca o cliente."""
        q = self.request.GET.get("q", "")
        qs = Dispositivo.objects.select_related("id_cliente").order_by("nombre_dispositivo")
        if q:
            qs = qs.filter(
            Q(nombre_dispositivo__icontains=q) |
            Q(marca__icontains=q) |
            Q(id_cliente__apellido__icontains=q)
        )
        return qs


# ==========================
# CREAR DISPOSITIVO
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class DispositivoCreateView(LoginRequiredMixin, CreateView):
    model = Dispositivo
    form_class = DispositivoForm
    template_name = "dispositivos/dispositivos_form.html"
    success_url = reverse_lazy("noctis:dispositivos_list")

    def form_valid(self, form):
        """Guarda correctamente el cliente y maneja marca personalizada."""
        dispositivo = form.save(commit=False)

        # ✅ Asignar cliente correctamente
        cliente = form.cleaned_data.get("id_cliente")
        dispositivo.id_cliente = cliente

        # ✅ Guardar marca personalizada si se selecciona "Otra"
        if form.cleaned_data.get("marca") == "Otra":
            otra_marca = form.cleaned_data.get("otra_marca")
            if otra_marca:
                dispositivo.marca = otra_marca

        dispositivo.save()
        messages.success(self.request, f"✅ Dispositivo '{dispositivo.nombre_dispositivo}' registrado correctamente.")
        return redirect(self.success_url)



# ==========================
# EDITAR DISPOSITIVO
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class DispositivoUpdateView(LoginRequiredMixin, UpdateView):
    model = Dispositivo
    form_class = DispositivoForm
    template_name = "dispositivos/dispositivos_form.html"
    success_url = reverse_lazy("noctis:dispositivos_list")

    def form_valid(self, form):
        """Permite actualizar marca personalizada."""
        dispositivo = form.save(commit=False)

        if form.cleaned_data.get("marca") == "Otra":
            otra_marca = form.cleaned_data.get("otra_marca")
            if otra_marca:
                dispositivo.marca = otra_marca

        dispositivo.save()
        messages.success(self.request, "✅ Dispositivo actualizado correctamente.")
        return redirect(self.success_url)


# ==========================
# ELIMINAR DISPOSITIVO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class DispositivoDeleteView(LoginRequiredMixin, DeleteView):
    model = Dispositivo
    template_name = "dispositivos/dispositivos_confirm_delete.html"
    success_url = reverse_lazy("noctis:dispositivos_list")

    def delete(self, request, *args, **kwargs):
        messages.success(request, "🗑️ Dispositivo eliminado correctamente.")
        return super().delete(request, *args, **kwargs)
