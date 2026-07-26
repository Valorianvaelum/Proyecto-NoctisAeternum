from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from NoctisApp.forms import OrdenTrabajoForm, ProveedorForm
from NoctisApp.models import (
    Cliente,
    Dispositivo,
    Empleado,
    Insumo,
    MovimientoInsumo,
    OrdenTrabajo,
    UsoInsumoOT,
)
from NoctisApp.services.stock import registrar_entrada, registrar_salida, usar_insumo_en_ot


class InventarioServiceTests(TestCase):
    def setUp(self):
        self.insumo = Insumo.objects.create(nombre="Pasta térmica", cantidad=10)
        self.cliente = Cliente.objects.create(
            nombre="Grace", apellido="Hopper", dni="23456789"
        )
        self.orden = OrdenTrabajo.objects.create(id_cliente=self.cliente)

    def test_entrada_y_salida_modifican_stock_una_sola_vez(self):
        registrar_entrada(self.insumo, 3, "Reposición")
        registrar_salida(self.insumo, 2, "Consumo")

        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 11)
        self.assertEqual(MovimientoInsumo.objects.count(), 2)

    def test_uso_en_ot_descuenta_una_vez_y_deja_ambos_registros(self):
        usar_insumo_en_ot(self.orden, self.insumo, 2, "Mantenimiento")

        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 8)
        self.assertEqual(UsoInsumoOT.objects.count(), 1)
        self.assertEqual(MovimientoInsumo.objects.count(), 1)

    def test_stock_insuficiente_revierte_toda_la_operacion(self):
        with self.assertRaises(ValidationError):
            usar_insumo_en_ot(self.orden, self.insumo, 11)

        self.insumo.refresh_from_db()
        self.assertEqual(self.insumo.cantidad, 10)
        self.assertFalse(UsoInsumoOT.objects.exists())
        self.assertFalse(MovimientoInsumo.objects.exists())


class OperacionesFormYVistaTests(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre="Katherine", apellido="Johnson", dni="34567890"
        )
        self.orden = OrdenTrabajo.objects.create(id_cliente=self.cliente)
        self.dispositivo = Dispositivo.objects.create(
            id_cliente=self.cliente,
            nombre_dispositivo="Notebook principal",
            tipo="Notebook",
        )
        self.empleado = Empleado.objects.create(
            nombre="Mary",
            apellido="Jackson",
            dni="45678901",
            email="mary@example.com",
        )

    def test_formulario_ot_usa_estados_reales_y_finaliza_con_fecha(self):
        form = OrdenTrabajoForm(
            data={
                "id_cliente": self.cliente.pk,
                "id_dispositivo": self.dispositivo.pk,
                "id_empleado": self.empleado.pk,
                "estado": "Finalizada",
                "diagnostico": "Resuelto",
                "observaciones": "",
            },
            instance=self.orden,
        )

        self.assertTrue(form.is_valid(), form.errors)
        orden = form.save()
        self.assertEqual(orden.estado, "Finalizada")
        self.assertIsNotNone(orden.fecha_cierre)

    def test_proveedor_rechaza_cuit_mal_formado(self):
        form = ProveedorForm(data={"razon_social": "Proveedor", "cuit": "ABC"})
        self.assertFalse(form.is_valid())
        self.assertIn("cuit", form.errors)

    def test_busqueda_de_insumos_no_consulta_campos_inexistentes(self):
        usuario = get_user_model().objects.create_user("operador", password="clave")
        Empleado.objects.create(
            nombre="Operador",
            apellido="Inventario",
            dni="89012345",
            email="operador@example.com",
            rol="Técnico",
            usuario=usuario,
        )
        self.client.force_login(usuario)
        Insumo.objects.create(nombre="Alcohol isopropílico", categoria="Limpieza")

        response = self.client.get(reverse("noctis:insumo_list"), {"q": "Limpieza"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["insumos"]), 1)
