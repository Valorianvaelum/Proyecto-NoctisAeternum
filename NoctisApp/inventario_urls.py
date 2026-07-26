from django.urls import path
from .views import (
    InsumoListView,
    InsumoCreateView,
    InsumoUpdateView,
    InsumoDeleteView,
    MovimientoCreateView,
    UsoInsumoOTCreateView,
)

app_name = "inventario"

urlpatterns = [
    # Gestión de insumos
    path("insumos/", InsumoListView.as_view(), name="insumo_list"),
    path("insumos/nuevo/", InsumoCreateView.as_view(), name="insumo_create"),
    path("insumos/<int:pk>/editar/", InsumoUpdateView.as_view(), name="insumo_update"),
    path("insumos/<int:pk>/eliminar/", InsumoDeleteView.as_view(), name="insumo_delete"),

    # Movimientos y usos
    path("movimientos/nuevo/", MovimientoCreateView.as_view(), name="movimiento_create"),
    path("ot/uso-insumo/nuevo/", UsoInsumoOTCreateView.as_view(), name="uso_insumo_ot_create"),
]
