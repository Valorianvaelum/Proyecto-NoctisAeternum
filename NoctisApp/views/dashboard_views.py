# ===========================================
# dashboard_views.py — Versión revisada y optimizada
# ===========================================

from django.views import View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render
from django.core.exceptions import PermissionDenied
from django.contrib.auth import get_user_model
from django.utils import timezone
from django.db.models.functions import TruncDate
from NoctisApp.models import (
    Cliente, Empleado, Factura, Insumo, OrdenTrabajo, Producto, Proveedor,
    SolicitudServicio,
)


# ==========================
# DASHBOARD GENERAL
# ==========================
class DashboardView(LoginRequiredMixin, View):
    """Panel principal del sistema Noctis Aeternum."""
    template_name = "NoctisApp/dashboard.html"

    def get(self, request, *args, **kwargs):
        notificaciones = []
        hoy = timezone.now()
        inicio_dia = hoy.replace(hour=0, minute=0, second=0, microsecond=0)

        # 🔸 Órdenes pendientes
        ordenes = OrdenTrabajo.objects.filter(estado__iexact="Pendiente")
        for ot in ordenes:
            notificaciones.append({
                "tipo": "orden",
                "mensaje": f"Orden #{ot.id_ot} - {ot.diagnostico or 'Pendiente de diagnóstico'}",
                "fecha": ot.fecha_ingreso,  # datetime real
                "fecha_str": ot.fecha_ingreso.strftime("%d/%m/%Y"),
            })

        # 🔸 Solicitudes del día
        solicitudes = SolicitudServicio.objects.filter(fecha_solicitud__gte=inicio_dia)
        for s in solicitudes:
            notificaciones.append({
                "tipo": "solicitud",
                "mensaje": f"Solicitud de {s.cliente} para {s.servicio}",
                "fecha": s.fecha_solicitud,
                "fecha_str": s.fecha_solicitud.strftime("%d/%m/%Y"),
            })

        # 🔸 Facturas emitidas hoy
        facturas = (
            Factura.objects.annotate(fecha_solo=TruncDate("fecha"))
            .filter(fecha_solo=timezone.now().date())
        )
        for f in facturas:
            notificaciones.append({
                "tipo": "factura",
                "mensaje": f"Factura #{f.id_factura} emitida a {f.id_cliente}",

                "fecha": f.fecha,
                "fecha_str": f.fecha.strftime("%d/%m/%Y"),
            })

        # 🔹 Ordenar notificaciones por fecha descendente
        notificaciones = sorted(notificaciones, key=lambda n: n["fecha"], reverse=True)

        # 🔹 Conteo de proveedores
        total_proveedores = Proveedor.objects.count()
        proveedores_activos = Proveedor.objects.filter(activo=True).count()
        proveedores_baja = Proveedor.objects.filter(activo=False).count()

        contexto = {
            "notificaciones": notificaciones,
            "total_proveedores": total_proveedores,
            "proveedores_activos": proveedores_activos,
            "proveedores_baja": proveedores_baja,
            "ordenes_pendientes": OrdenTrabajo.objects.filter(
                estado__in=["Pendiente", "En proceso"]
            ).count(),
            "solicitudes_pendientes": SolicitudServicio.objects.filter(
                estado__in=["Pendiente", "En proceso"]
            ).count(),
            "facturas_pendientes": Factura.objects.filter(estado="pendiente").count(),
            "alertas_stock": Producto.objects.filter(activo=True, stock__lte=2).count()
            + sum(1 for insumo in Insumo.objects.filter(activo=True) if insumo.bajo_stock()),
        }

        return render(request, self.template_name, contexto)


# ==========================
# DASHBOARD ADMINISTRADOR
# ==========================
class AdminDashboardView(LoginRequiredMixin, View):
    """Panel especial para administradores."""
    template_name = "dashboard/admin_dashboard.html"

    def get(self, request, *args, **kwargs):
        if not request.user.is_superuser and not request.user.is_staff:
            raise PermissionDenied("No tiene permisos para acceder al panel administrativo.")

        contexto = {
            "usuarios_totales": get_user_model().objects.count(),
            "usuarios_activos": get_user_model().objects.filter(is_active=True).count(),
            "empleados_totales": Empleado.objects.count(),
            "empleados_activos": Empleado.objects.filter(activo=True).count(),
            "clientes_totales": Cliente.objects.count(),
            "productos_activos": Producto.objects.filter(activo=True).count(),
            "ordenes_abiertas": OrdenTrabajo.objects.filter(
                estado__in=["Pendiente", "En proceso"]
            ).count(),
            "facturas_pendientes": Factura.objects.filter(estado="pendiente").count(),
        }
        return render(request, self.template_name, contexto)
