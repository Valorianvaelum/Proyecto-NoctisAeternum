# ===========================================
# producto_views.py — Versión final coherente
# ===========================================

from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView, FormView
from django.utils.decorators import method_decorator
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.db.models.deletion import RestrictedError
from django.shortcuts import redirect, get_object_or_404
from NoctisApp.models import Producto
from NoctisApp.decorators import role_required
from NoctisApp.services.productos import ajustar_stock_producto
from NoctisApp.forms import (
    ClienteForm, EmpleadoForm, ProductoForm, ServicioForm, AjusteStockProductoForm,
    SolicitudServicioForm, DispositivoForm, OrdenTrabajoForm,
    FacturaForm, CajaForm, MovimientoCajaForm, ReabrirCajaForm,
    InsumoForm, MovimientoInsumoForm, UsoInsumoOTForm, ProveedorForm
)



# ==========================
# LISTADO DE PRODUCTOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Técnico", "Soporte"), name="dispatch")
class ProductoListView(LoginRequiredMixin, ListView):
    model = Producto
    template_name = "productos/productos_list.html"
    context_object_name = "productos"
    paginate_by = 20
    ordering = ["nombre"]

    def get_queryset(self):
        """Permite buscar productos por nombre, descripción o proveedor."""
        q = self.request.GET.get("q", "").strip()
        qs = super().get_queryset().select_related("id_proveedor").order_by("nombre")
        if q:
            qs = qs.filter(
                Q(nombre__icontains=q)
                | Q(descripcion__icontains=q)
                | Q(id_proveedor__razon_social__icontains=q)
            )
        return qs



# ==========================
# DETALLE DE PRODUCTO
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Ventas", "Técnico", "Soporte"), name="dispatch")
class ProductoDetailView(LoginRequiredMixin, DetailView):
    model = Producto
    template_name = "productos/productos_detail.html"
    context_object_name = "producto"


# ==========================
# CREAR PRODUCTO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ProductoCreateView(LoginRequiredMixin, CreateView):
    model = Producto
    form_class = ProductoForm
    template_name = "productos/productos_form.html"
    success_url = reverse_lazy("noctis:productos_list")

    def form_valid(self, form):
        messages.success(self.request, "✅ Producto creado correctamente.")
        return super().form_valid(form)


# ==========================
# EDITAR PRODUCTO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ProductoUpdateView(LoginRequiredMixin, UpdateView):
    model = Producto
    form_class = ProductoForm
    template_name = "productos/productos_form.html"
    success_url = reverse_lazy("noctis:productos_list")

    def form_valid(self, form):
        messages.success(self.request, "🔧 Producto actualizado correctamente.")
        return super().form_valid(form)


# ==========================
# ELIMINAR PRODUCTO
# ==========================
@method_decorator(role_required("Administrador"), name="dispatch")
class ProductoDeleteView(LoginRequiredMixin, DeleteView):
    model = Producto
    template_name = "productos/productos_confirm_delete.html"
    success_url = reverse_lazy("noctis:productos_list")

    def puede_eliminarse(self, obj):
        """Devuelve True si el producto no está asociado a facturas u órdenes."""
        tiene_referencias = (
            hasattr(obj, "items_producto") and obj.items_producto.exists()
        ) or (
            hasattr(obj, "orden_trabajo_items") and obj.orden_trabajo_items.exists()
        )
        return not tiene_referencias

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        self.object.activo = False
        self.object.save(update_fields=["activo", "ultima_modificacion"])
        messages.success(request, f"Producto '{self.object.nombre}' desactivado correctamente.")
        return redirect(self.success_url)


@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class ProductoStockView(LoginRequiredMixin, FormView):
    form_class = AjusteStockProductoForm
    template_name = "productos/productos_stock_form.html"

    def dispatch(self, request, *args, **kwargs):
        self.producto = get_object_or_404(Producto, pk=kwargs["pk"])
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["producto"] = self.producto
        return contexto

    def form_valid(self, form):
        try:
            ajustar_stock_producto(
                producto=self.producto,
                cantidad=form.cleaned_data["cantidad"],
                tipo=form.cleaned_data["tipo"],
                motivo=form.cleaned_data["motivo"],
                user=self.request.user,
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
            return self.form_invalid(form)
        messages.success(self.request, "Stock actualizado y movimiento registrado.")
        return redirect("noctis:productos_detail", pk=self.producto.pk)
