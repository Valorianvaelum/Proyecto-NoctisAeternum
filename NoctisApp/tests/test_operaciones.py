from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from NoctisApp.models import (
    Cliente,
    Dispositivo,
    Empleado,
    Factura,
    MovimientoProducto,
    OrdenTrabajo,
    Producto,
    Proveedor,
    Servicio,
    SolicitudServicio,
)
from NoctisApp.services.operaciones import convertir_solicitud_en_ot
from NoctisApp.services.presupuestos import aprobar_presupuesto, crear_presupuesto
from NoctisApp.services.productos import ajustar_stock_producto


class OperacionesIntegradasTests(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre="Dorothy", apellido="Vaughan", dni="56789012"
        )
        self.dispositivo = Dispositivo.objects.create(
            id_cliente=self.cliente,
            nombre_dispositivo="Equipo principal",
            tipo="PC Escritorio",
        )
        self.empleado = Empleado.objects.create(
            nombre="Alan",
            apellido="Turing",
            dni="67890123",
            email="alan@example.com",
        )
        self.servicio = Servicio.objects.create(
            nombre="Diagnóstico avanzado", precio_base=Decimal("100.00")
        )
        proveedor = Proveedor.objects.create(razon_social="Componentes SRL")
        self.producto = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Memoria ram",
            precio_lista=Decimal("50.00"),
            stock=10,
        )

    def test_solicitud_genera_una_unica_ot_y_pasa_a_en_proceso(self):
        solicitud = SolicitudServicio.objects.create(
            cliente=self.cliente,
            dispositivo=self.dispositivo,
            servicio=self.servicio,
            empleado_asignado=self.empleado,
        )

        orden, creada = convertir_solicitud_en_ot(solicitud)
        misma_orden, creada_de_nuevo = convertir_solicitud_en_ot(solicitud)

        solicitud.refresh_from_db()
        self.assertTrue(creada)
        self.assertFalse(creada_de_nuevo)
        self.assertEqual(orden.pk, misma_orden.pk)
        self.assertEqual(OrdenTrabajo.objects.count(), 1)
        self.assertEqual(solicitud.estado, "En proceso")

    def test_presupuesto_aprobado_genera_una_factura_y_descuenta_stock_una_vez(self):
        presupuesto = crear_presupuesto(
            cliente=self.cliente,
            dispositivo=self.dispositivo,
            productos=[(self.producto.pk, 2)],
            servicios=[(self.servicio.pk, 1)],
            descuento=Decimal("10.00"),
            validez_hasta=date.today() + timedelta(days=10),
        )

        factura, creada = aprobar_presupuesto(presupuesto)
        misma_factura, creada_de_nuevo = aprobar_presupuesto(presupuesto)

        presupuesto.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertTrue(creada)
        self.assertFalse(creada_de_nuevo)
        self.assertEqual(factura.pk, misma_factura.pk)
        self.assertEqual(Factura.objects.filter(id_presupuesto=presupuesto).count(), 1)
        self.assertEqual(presupuesto.estado, "Aprobado")
        self.assertEqual(self.producto.stock, 8)
        self.assertEqual(MovimientoProducto.objects.count(), 1)

    def test_aprobacion_sin_stock_revierte_factura_y_presupuesto(self):
        presupuesto = crear_presupuesto(
            cliente=self.cliente,
            dispositivo=None,
            productos=[(self.producto.pk, 11)],
            servicios=[],
        )

        with self.assertRaises(ValidationError):
            aprobar_presupuesto(presupuesto)

        presupuesto.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(presupuesto.estado, "Pendiente")
        self.assertEqual(self.producto.stock, 10)
        self.assertFalse(Factura.objects.filter(id_presupuesto=presupuesto).exists())

    def test_ajuste_producto_deja_trazabilidad(self):
        ajustar_stock_producto(
            producto=self.producto,
            cantidad=3,
            tipo="salida",
            motivo="Recuento físico",
        )
        self.producto.refresh_from_db()
        movimiento = MovimientoProducto.objects.get()
        self.assertEqual(self.producto.stock, 7)
        self.assertEqual(movimiento.stock_anterior, 10)
        self.assertEqual(movimiento.stock_posterior, 7)


class PermisosOperativosTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("ventas", password="clave")
        Empleado.objects.create(
            nombre="Usuario",
            apellido="Ventas",
            dni="78901234",
            email="ventas@example.com",
            rol="Ventas",
            usuario=self.usuario,
        )
        proveedor = Proveedor.objects.create(razon_social="Proveedor permisos")
        self.producto = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Mouse",
            precio_lista=Decimal("20.00"),
            stock=2,
        )
        self.client.force_login(self.usuario)

    def test_ventas_no_puede_ajustar_stock(self):
        response = self.client.get(reverse("noctis:productos_stock", args=[self.producto.pk]))
        self.assertEqual(response.status_code, 403)

    def test_ventas_puede_consultar_presupuestos(self):
        response = self.client.get(reverse("noctis:presupuesto_list"))
        self.assertEqual(response.status_code, 200)


class InterfazOperativaTests(TestCase):
    def test_pantallas_principales_renderizan_con_el_nuevo_shell(self):
        usuario = get_user_model().objects.create_superuser(
            "admin_ui", "admin-ui@example.com", "clave"
        )
        self.client.force_login(usuario)
        urls = [
            reverse("noctis:dashboard"),
            reverse("noctis:solicitudes_list"),
            reverse("noctis:ordenes_list"),
            reverse("noctis:presupuesto_list"),
            reverse("noctis:productos_list"),
            reverse("noctis:insumo_list"),
            reverse("noctis:facturas_list"),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Noctis")
