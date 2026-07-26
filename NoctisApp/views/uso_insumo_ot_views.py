# ===========================================
# uso_insumo_ot_views.py — Versión revisada y optimizada
# ===========================================

from django.views.generic import FormView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.urls import reverse_lazy
from django.shortcuts import redirect
from django.core.exceptions import ValidationError
from django.utils.decorators import method_decorator
from NoctisApp.decorators import role_required
from NoctisApp.forms import (
    ClienteForm, EmpleadoForm, ProductoForm, ServicioForm,
    SolicitudServicioForm, DispositivoForm, OrdenTrabajoForm,
    FacturaForm, CajaForm, MovimientoCajaForm, ReabrirCajaForm,
    InsumoForm, MovimientoInsumoForm, UsoInsumoOTForm, ProveedorForm
)

from NoctisApp.services.stock import usar_insumo_en_ot


# ==========================
# REGISTRO DE USO DE INSUMOS EN OT
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class UsoInsumoOTCreateView(LoginRequiredMixin, FormView):
    """Registra el uso de un insumo dentro de una Orden de Trabajo (OT)."""
    form_class = UsoInsumoOTForm
    template_name = "inventario/uso_insumo_ot_form.html"
    success_url = reverse_lazy("noctis:insumo_list")

    def get_success_url(self):
        """Redirige al detalle de la OT si está disponible."""
        ot_id = self.request.POST.get("orden_trabajo")
        if ot_id:
            return reverse_lazy("noctis:ordenes_detail", kwargs={"pk": ot_id})
        return super().get_success_url()

    def form_valid(self, form):
        """Registra el uso del insumo en la OT y actualiza el stock."""
        orden_trabajo = form.cleaned_data["orden_trabajo"]
        insumo = form.cleaned_data["insumo"]
        cantidad = form.cleaned_data["cantidad"]
        detalle = form.cleaned_data.get("detalle") or ""
        user = self.request.user if self.request.user.is_authenticated else None

        try:
            usar_insumo_en_ot(orden_trabajo, insumo, cantidad, detalle, user=user)
        except (ValueError, ValidationError) as e:
            form.add_error(None, e)
            messages.error(self.request, "No se pudo registrar el uso del insumo.")
            return self.form_invalid(form)
        except Exception as e:
            messages.error(self.request, f"❌ Error inesperado: {str(e)}")
            return self.form_invalid(form)

        messages.success(
            self.request,
            f"🧰 Se registró el uso de {cantidad}x '{insumo.nombre}' en la OT #{orden_trabajo.pk}."
        )

        # Si la OT fue enviada como parámetro, redirigimos directamente al detalle
        ot_id = self.request.POST.get("orden_trabajo")
        if ot_id:
            return redirect("noctis:ordenes_detail", pk=ot_id)

        return super().form_valid(form)
