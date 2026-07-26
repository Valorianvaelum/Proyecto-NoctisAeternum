# ===========================================
# reporte_views.py — Versión revisada y optimizada
# ===========================================

from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import ListView
from django.db.models import Q
from NoctisApp.models import Reporte


# ==========================
# DASHBOARD DE REPORTES
# ==========================
class ReporteDashboardView(LoginRequiredMixin, ListView):
    """Panel principal de reportes y estadísticas generales del sistema Noctis Aeternum."""
    model = Reporte
    template_name = "reportes/reporte_dashboard.html"
    context_object_name = "reportes"
    paginate_by = 20
    ordering = ["-fecha"]

    def get_queryset(self):
        """Permite buscar y listar reportes ordenados por fecha descendente."""
        q = self.request.GET.get("q", "")
        qs = Reporte.objects.all().order_by("-fecha")
        if q:
            qs = qs.filter(
                Q(titulo__icontains=q)
                | Q(descripcion__icontains=q)
            )
        return qs

    def get_context_data(self, **kwargs):
        """Agrega métricas adicionales al contexto."""
        context = super().get_context_data(**kwargs)
        context["total_reportes"] = Reporte.objects.count()
        context["ultimos_reportes"] = Reporte.objects.all().order_by("-fecha")[:5]
        return context
