# ===========================================
# empleado_views.py — versión final con control total por roles
# ===========================================

from django.shortcuts import redirect, get_object_or_404
from django.views.generic import ListView, DetailView, CreateView, UpdateView, View, TemplateView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.contrib.auth.models import User
from django.utils.decorators import method_decorator
from NoctisApp.decorators import role_required
from ..models import Empleado, OrdenTrabajo, SolicitudServicio
from NoctisApp.forms import EmpleadoForm
import secrets
import string


def sincronizar_usuario(empleado, usuario):
    """Mantiene alineados el perfil laboral y la cuenta de autenticación."""
    usuario.first_name = empleado.nombre
    usuario.last_name = empleado.apellido
    usuario.email = empleado.email
    usuario.is_active = empleado.activo
    usuario.is_staff = empleado.rol in {"Administrador", "Encargado"}
    usuario.is_superuser = empleado.rol == "Administrador"
    usuario.save(
        update_fields=[
            "first_name", "last_name", "email", "is_active", "is_staff", "is_superuser"
        ]
    )


# ==========================
# LISTADO DE EMPLEADOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class EmpleadoListView(LoginRequiredMixin, ListView):
    model = Empleado
    template_name = "empleados/empleados_list.html"
    context_object_name = "empleados"
    paginate_by = 20
    ordering = ["apellido", "nombre"]

    def get_queryset(self):
        q = self.request.GET.get("q", "")
        qs = Empleado.objects.all().order_by("apellido", "nombre")
        if q:
            qs = qs.filter(
                Q(nombre__icontains=q) |
                Q(apellido__icontains=q) |
                Q(rol__icontains=q)
            )
        return qs


# ==========================
# DETALLE DE EMPLEADO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class EmpleadoDetailView(LoginRequiredMixin, DetailView):
    model = Empleado
    template_name = "empleados/empleados_detail.html"
    context_object_name = "empleado"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        empleado = self.object
        context["ordenes_asignadas"] = OrdenTrabajo.objects.filter(id_empleado=empleado)
        context["solicitudes_asignadas"] = SolicitudServicio.objects.filter(
            empleado_asignado=empleado
        ).select_related("servicio", "cliente")
        return context


# ==========================
# CREAR EMPLEADO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class EmpleadoCreateView(LoginRequiredMixin, CreateView):
    model = Empleado
    form_class = EmpleadoForm
    template_name = "empleados/empleados_form.html"

    def generar_contrasena(self, length=8):
        caracteres = string.ascii_letters + string.digits + "!@#$%&*?"
        return ''.join(secrets.choice(caracteres) for _ in range(length))

    @transaction.atomic
    def form_valid(self, form):
        empleado = form.save(commit=False)
        usuario_actual = getattr(self.request.user, "empleado", None)

        # 🔒 Restricción de Encargado
        if usuario_actual and usuario_actual.rol == "Encargado":
            if empleado.rol in ["Administrador", "Encargado"]:
                messages.error(
                    self.request,
                    "⚠️ No tiene permisos para crear usuarios con rol de Administrador o Encargado."
                )
                return redirect("noctis:empleados_list")

        username = empleado.email.split('@')[0].lower()
        password = self.generar_contrasena()

        if User.objects.filter(username=username).exists():
            username = f"{username}_{secrets.randbelow(900) + 100}"

        user = User.objects.create_user(
            username=username,
            email=empleado.email,
            password=password,
            first_name=empleado.nombre,
            last_name=empleado.apellido,
        )

        empleado.usuario = user
        empleado.save()
        sincronizar_usuario(empleado, user)

        self.request.session["nuevo_empleado"] = {
            "nombre": f"{empleado.nombre} {empleado.apellido}",
            "usuario": username,
            "password": password,
            "email": empleado.email,
        }

        messages.success(self.request, f"✅ Empleado '{empleado}' creado correctamente.")
        return redirect("noctis:empleado_registro_exitoso")


# ==========================
# MODAL DE ÉXITO
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class EmpleadoRegistroExitosoView(LoginRequiredMixin, TemplateView):
    template_name = "empleados/empleado_exito.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        data = self.request.session.pop("nuevo_empleado", None)
        if data:
            context.update(data)
        return context


# ==========================
# EDITAR EMPLEADO
# ==========================
@method_decorator(role_required("Administrador"), name="dispatch")
class EmpleadoUpdateView(LoginRequiredMixin, UpdateView):
    model = Empleado
    form_class = EmpleadoForm
    template_name = "empleados/empleados_form.html"
    success_url = reverse_lazy("noctis:empleados_list")

    @transaction.atomic
    def form_valid(self, form):
        empleado = form.save(commit=False)
        empleado.nombre = empleado.nombre.capitalize()
        empleado.apellido = empleado.apellido.capitalize()
        empleado.save()
        if empleado.usuario_id:
            sincronizar_usuario(empleado, empleado.usuario)
        messages.success(self.request, "✅ Empleado actualizado correctamente.")
        return redirect(self.success_url)


# ==========================
# ALTA / BAJA DE EMPLEADOS
# ==========================
@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class EmpleadoBajaView(LoginRequiredMixin, View):
    @transaction.atomic
    def post(self, request, pk):
        empleado = get_object_or_404(Empleado, pk=pk)
        actor = getattr(request.user, "empleado", None)
        if empleado.usuario_id == request.user.id:
            messages.error(request, "No puede dar de baja su propia cuenta.")
            return redirect("noctis:empleados_list")
        if actor and actor.rol == "Encargado" and empleado.rol in {"Administrador", "Encargado"}:
            messages.error(request, "Un encargado no puede dar de baja administradores o encargados.")
            return redirect("noctis:empleados_list")
        empleado.activo = False
        empleado.save(update_fields=["activo"])
        if empleado.usuario_id:
            sincronizar_usuario(empleado, empleado.usuario)
        messages.warning(request, f"🚫 Empleado '{empleado}' dado de baja correctamente.")
        return redirect("noctis:empleados_list")


@method_decorator(role_required("Administrador", "Encargado"), name="dispatch")
class EmpleadoAltaView(LoginRequiredMixin, View):
    @transaction.atomic
    def post(self, request, pk):
        empleado = get_object_or_404(Empleado, pk=pk)
        actor = getattr(request.user, "empleado", None)
        if actor and actor.rol == "Encargado" and empleado.rol in {"Administrador", "Encargado"}:
            messages.error(request, "Un encargado no puede reactivar administradores o encargados.")
            return redirect("noctis:empleados_list")
        empleado.activo = True
        empleado.save(update_fields=["activo"])
        if empleado.usuario_id:
            sincronizar_usuario(empleado, empleado.usuario)
        messages.success(request, f"✅ Empleado '{empleado}' reactivado correctamente.")
        return redirect("noctis:empleados_list")
