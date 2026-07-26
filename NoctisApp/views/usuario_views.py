# ===========================================
# usuario_views.py — versión revisada y estable
# ===========================================

from django.views.generic import CreateView
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.urls import reverse_lazy
from django.contrib import messages
from django.shortcuts import redirect
from NoctisApp.forms import (
    ClienteForm, EmpleadoForm, ProductoForm, ServicioForm,
    SolicitudServicioForm, DispositivoForm, OrdenTrabajoForm,
    FacturaForm, CajaForm, MovimientoCajaForm, ReabrirCajaForm,
    InsumoForm, MovimientoInsumoForm, UsoInsumoOTForm, ProveedorForm
)
from NoctisApp.forms import RegistroUsuarioForm


# ==========================
# REGISTRO DE USUARIOS
# ==========================
class RegistroUsuarioView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    """
    Permite a los administradores registrar nuevos usuarios del sistema.
    Solo los superusuarios pueden acceder a esta vista.
    """
    form_class = RegistroUsuarioForm
    template_name = "usuarios/registro_usuario.html"
    success_url = reverse_lazy("noctis:dashboard")

    def test_func(self):
        """Verifica si el usuario actual es superusuario."""
        return self.request.user.is_superuser

    def handle_no_permission(self):
        """Muestra mensaje si el usuario no tiene permisos y redirige al dashboard."""
        messages.error(self.request, "❌ No tienes permiso para crear nuevos usuarios.")
        return redirect("noctis:dashboard")

    def form_valid(self, form):
        """Guarda el nuevo usuario y muestra mensaje de confirmación."""
        user = form.save()
        messages.success(self.request, f"✅ Usuario '{user.username}' creado correctamente.")
        return super().form_valid(form)
