# ===========================================
# caja_views.py — versión actualizada y estable
# ===========================================

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.utils import timezone
from django.db import transaction
from django.db.models import Sum
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from django.core.exceptions import ValidationError
from decimal import Decimal

from NoctisApp.models import Caja, MovimientoCaja
from NoctisApp.forms import CajaForm, MovimientoCajaForm
from NoctisApp.decorators import role_required
from NoctisApp.services.finanzas import (
    cerrar_caja_automatica,
    registrar_movimiento_caja_automatico,
)


# ==========================
# LISTADO DE CAJAS
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class CajaListView(LoginRequiredMixin, ListView):
    model = Caja
    template_name = "caja/caja_list.html"
    context_object_name = "cajas"
    ordering = ["-fecha_apertura"]

    def get_queryset(self):
        return Caja.objects.order_by("-fecha_apertura")


# ==========================
# DETALLE DE CAJA
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class CajaDetailView(LoginRequiredMixin, DetailView):
    model = Caja
    template_name = "caja/caja_detail.html"
    context_object_name = "caja"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        movimientos = self.object.movimientos.select_related("caja", "empleado").order_by("-fecha")

        ingresos = movimientos.filter(tipo="ingreso").aggregate(total=Sum("monto"))["total"] or Decimal("0.00")
        egresos = movimientos.filter(tipo="egreso").aggregate(total=Sum("monto"))["total"] or Decimal("0.00")

        context["movimientos"] = movimientos
        context["ingresos"] = ingresos
        context["egresos"] = egresos
        context["saldo_final"] = self.object.saldo_final()
        return context


# ==========================
# APERTURA DE CAJA
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class CajaCreateView(LoginRequiredMixin, CreateView):
    model = Caja
    form_class = CajaForm
    template_name = "caja/caja_form.html"
    success_url = reverse_lazy("noctis:caja_list")

    def form_valid(self, form):
        if Caja.objects.filter(habilitada=True).exists():
            messages.warning(
                self.request,
                "⚠️ Ya existe una caja abierta. Cierre la caja actual antes de abrir una nueva."
            )
            return redirect("noctis:caja_list")

        caja = form.save(commit=False)
        caja.usuario_responsable = self.request.user
        caja.saldo_actual = caja.saldo_inicial
        caja.save()
        messages.success(self.request, f"💼 Caja '{caja.nombre}' abierta correctamente.")
        return redirect(self.success_url)


# ==========================
# CIERRE DE CAJA
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class CajaCloseView(LoginRequiredMixin, DetailView):
    model = Caja
    template_name = "caja/caja_confirm_close.html"
    success_url = reverse_lazy("noctis:caja_list")

    def post(self, request, *args, **kwargs):
        caja = self.get_object()
        if not caja.habilitada:
            messages.warning(request, "La caja ya se encuentra cerrada.")
            return redirect(self.success_url)
        cerrar_caja_automatica(caja)
        messages.success(request, f"🧾 Caja '{caja.nombre}' cerrada correctamente. Saldo final: ${caja.saldo_final()}")
        return redirect(self.success_url)


# ==========================
# MOVIMIENTOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class MovimientoCajaListView(LoginRequiredMixin, ListView):
    model = MovimientoCaja
    template_name = "caja/movimientos_caja.html"
    context_object_name = "movimientos"

    def get_queryset(self):
        return MovimientoCaja.objects.select_related("caja", "empleado").order_by("-fecha")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        caja_activa = Caja.objects.filter(habilitada=True).first()
        context["caja_activa"] = caja_activa
        context["caja_abierta"] = bool(caja_activa)
        context["cajas_cerradas_existentes"] = Caja.objects.filter(habilitada=False).exists()
        return context


# ==========================
# CREAR MOVIMIENTO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class MovimientoCajaCreateView(LoginRequiredMixin, CreateView):
    model = MovimientoCaja
    form_class = MovimientoCajaForm
    template_name = "caja/movimientos_caja_form.html"
    success_url = reverse_lazy("noctis:movimientos_caja")

    def form_valid(self, form):
        caja = Caja.objects.filter(habilitada=True).first()

        # 🛑 Validación: impedir movimientos si la caja está cerrada o inactiva
        if not caja or not caja.habilitada:
            messages.warning(
                self.request,
                "⚠️ No se pueden registrar movimientos. No hay una caja activa o la actual está cerrada."
            )
            return redirect("noctis:movimientos_caja")

        from NoctisApp.models import Empleado
        try:
            empleado = Empleado.objects.get(usuario=self.request.user)
        except Empleado.DoesNotExist:
            empleado = None

        try:
            registrar_movimiento_caja_automatico(
                tipo=form.cleaned_data["tipo"],
                concepto=form.cleaned_data.get("descripcion") or "Movimiento manual",
                monto=form.cleaned_data["monto"],
                empleado=empleado,
                caja=caja,
            )
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
            return self.form_invalid(form)
        messages.success(self.request, "✅ Movimiento de caja registrado correctamente.")
        return redirect(self.success_url)


# ==========================
# EDITAR MOVIMIENTO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class MovimientoCajaUpdateView(LoginRequiredMixin, UpdateView):
    model = MovimientoCaja
    form_class = MovimientoCajaForm
    template_name = "caja/movimientos_caja_form.html"
    success_url = reverse_lazy("noctis:movimientos_caja")

    def form_valid(self, form):
        messages.error(self.request, "Los movimientos contabilizados no se pueden editar. Registre un contramovimiento.")
        return redirect(self.success_url)


# ==========================
# ELIMINAR MOVIMIENTO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class MovimientoCajaDeleteView(LoginRequiredMixin, DeleteView):
    model = MovimientoCaja
    template_name = "caja/movimiento_caja_confirm_delete.html"
    success_url = reverse_lazy("noctis:movimientos_caja")

    def post(self, request, *args, **kwargs):
        messages.error(request, "Los movimientos contabilizados no se pueden eliminar.")
        return redirect(self.success_url)


# ==========================
# ELIMINAR CAJA
# ==========================
@method_decorator(role_required("Administrador"), name="dispatch")
class CajaDeleteView(LoginRequiredMixin, DeleteView):
    model = Caja
    template_name = "caja/caja_confirm_delete.html"
    success_url = reverse_lazy("noctis:caja_list")

    def post(self, request, *args, **kwargs):
        messages.error(request, "Las cajas forman parte del historial financiero y no se pueden eliminar.")
        return redirect(self.success_url)


# ==========================
# CIERRE DIARIO AUTOMÁTICO
# ==========================
@role_required("Administrador")
@require_POST
@transaction.atomic
def cierre_diario(request):
    caja = Caja.objects.select_for_update().filter(habilitada=True).first()

    if not caja:
        messages.warning(request, "⚠️ No hay una caja activa para cerrar.")
        return redirect("noctis:movimientos_caja")

    caja.cerrar()
    messages.success(request, "✅ Caja cerrada correctamente. Se registró el cierre diario.")
    return redirect("noctis:movimientos_caja")


# ==========================
# REABRIR CAJA
# ==========================
@role_required("Administrador", "Encargado")
@transaction.atomic
def reabrir_caja(request):
    if request.method == "POST":
        if Caja.objects.select_for_update().filter(habilitada=True).exists():
            messages.error(request, "Ya existe una caja abierta. Ciérrela antes de reabrir otra.")
            return redirect("noctis:movimientos_caja")
        caja_id = request.POST.get("caja_id")
        caja = get_object_or_404(Caja.objects.select_for_update(), pk=caja_id)
        caja.reabrir()
        messages.success(request, f"💼 Caja '{caja.nombre}' reabierta correctamente.")
        return redirect("noctis:movimientos_caja")

    cajas_cerradas = Caja.objects.filter(habilitada=False)
    return render(request, "caja/reabrir_caja.html", {"cajas_cerradas": cajas_cerradas})


# ==========================
# PANEL CAJA
# ==========================
@role_required("Administrador", "Encargado")
def panel_caja(request):
    cajas_cerradas_existentes = Caja.objects.filter(habilitada=False).exists()
    movimientos = MovimientoCaja.objects.select_related("caja", "empleado").order_by("-fecha")
    return render(request, "caja/movimientos_caja.html", {
        "movimientos": movimientos,
        "cajas_cerradas_existentes": cajas_cerradas_existentes,
    })
