# ===========================================
# orden_trabajo_views.py — con control de roles
# ===========================================

from django.shortcuts import redirect, get_object_or_404
from django.contrib import messages
from django.urls import reverse_lazy
from django.views.generic import ListView, CreateView, UpdateView, DetailView, DeleteView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import JsonResponse
from django.utils.decorators import method_decorator

from NoctisApp.models import OrdenTrabajo, Cliente, Dispositivo, Empleado, Factura
from NoctisApp.forms import OrdenTrabajoForm
from NoctisApp.decorators import role_required  # ✅ Importar el sistema de roles

# ==========================
# LISTADO DE ÓRDENES DE TRABAJO
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class OrdenTrabajoListView(LoginRequiredMixin, ListView):
    model = OrdenTrabajo
    template_name = "ordenes/ordenes_list.html"
    context_object_name = "ordenes"
    paginate_by = 20
    ordering = ["-fecha_ingreso"]

    def get_queryset(self):
        q = self.request.GET.get("q", "")
        qs = (
            OrdenTrabajo.objects.select_related("id_cliente", "id_dispositivo", "id_empleado")
            .order_by("-fecha_ingreso")
        )
        if q:
            qs = qs.filter(
                Q(id_cliente__apellido__icontains=q)
                | Q(id_cliente__nombre__icontains=q)
                | Q(id_dispositivo__nombre_dispositivo__icontains=q)
                | Q(id_empleado__apellido__icontains=q)
                | Q(id_empleado__nombre__icontains=q)
                | Q(estado__icontains=q)
            )
        return qs


# ==========================
# DETALLE DE UNA OT
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico", "Soporte"), name="dispatch")
class OrdenTrabajoDetailView(LoginRequiredMixin, DetailView):
    model = OrdenTrabajo
    template_name = "ordenes/ordenes_detail.html"
    context_object_name = "ot"


# ==========================
# CREAR NUEVA OT
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Soporte", "Ventas"), name="dispatch")
class OrdenTrabajoCreateView(LoginRequiredMixin, CreateView):
    model = OrdenTrabajo
    form_class = OrdenTrabajoForm
    template_name = "ordenes/ordenes_form.html"
    success_url = reverse_lazy("noctis:ordenes_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        cliente_id = self.request.GET.get("cliente") or self.request.POST.get("id_cliente")
        if cliente_id:
            kwargs["data"] = kwargs.get("data", {}).copy()
            kwargs["data"]["id_cliente"] = cliente_id
        return kwargs

    def form_valid(self, form):
        ot = form.save(commit=False)

        if ot.estado not in ["Pendiente", "Ingresada"]:
            ot.estado = "Pendiente"

        if not ot.id_cliente.activo:
            messages.error(self.request, "❌ No se puede crear una OT para un cliente inactivo.")
            return redirect("noctis:ordenes_list")

        ot.save()
        messages.success(self.request, f"✅ Orden de trabajo #{ot.id_ot} creada correctamente.")
        return redirect(self.success_url)


# ==========================
# CARGA DE DISPOSITIVOS POR CLIENTE (AJAX)
# ==========================
@role_required("Administrador", "Encargado", "Soporte", "Técnico")
def get_dispositivos_por_cliente(request, cliente_id):
    if request.method != "GET":
        return JsonResponse({"error": "Método no permitido"}, status=405)

    try:
        dispositivos = Dispositivo.objects.filter(id_cliente_id=cliente_id)
        data = [{"id": d.id_dispositivo, "nombre": d.nombre_dispositivo} for d in dispositivos]

        print(f"[INFO] Cliente #{cliente_id}: {len(data)} dispositivo(s) encontrado(s).")
        return JsonResponse(data, safe=False)

    except Exception as e:
        print(f"[ERROR] Al cargar dispositivos del cliente {cliente_id}: {e}")
        return JsonResponse({"error": "Error al obtener los dispositivos."}, status=500)


# ==========================
# EDITAR OT
# ==========================
@method_decorator(role_required("Administrador", "Encargado", "Técnico"), name="dispatch")
class OrdenTrabajoUpdateView(LoginRequiredMixin, UpdateView):
    model = OrdenTrabajo
    form_class = OrdenTrabajoForm
    template_name = "ordenes/ordenes_form.html"
    success_url = reverse_lazy("noctis:ordenes_list")

    def form_valid(self, form):
        ot = form.save(commit=False)

        if not ot.id_cliente.activo:
            messages.error(self.request, "❌ El cliente asociado está inactivo. No puede modificarse.")
            return redirect("noctis:ordenes_list")

        ot.save()
        messages.success(self.request, f"🧾 Orden de trabajo #{ot.id_ot} actualizada correctamente.")
        return redirect(self.success_url)


# ==========================
# ELIMINAR ORDEN DE TRABAJO (con validación)
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class OrdenTrabajoDeleteView(LoginRequiredMixin, DeleteView):
    model = OrdenTrabajo
    template_name = "ordenes/ordenes_confirm_delete.html"
    success_url = reverse_lazy("noctis:ordenes_list")

    def delete(self, request, *args, **kwargs):
        self.object = self.get_object()
        tiene_factura = Factura.objects.filter(id_ot=self.object).exists()

        if tiene_factura:
            messages.error(
                request,
                "❌ No se puede eliminar esta Orden de Trabajo porque está asociada a una factura existente."
            )
            return redirect("noctis:ordenes_list")

        messages.success(request, f"🗑️ Orden de trabajo #{self.object.id_ot} eliminada correctamente.")
        return super().delete(request, *args, **kwargs)
