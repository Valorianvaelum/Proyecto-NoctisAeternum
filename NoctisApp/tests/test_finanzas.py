from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse

from NoctisApp.models import Caja, Cliente, Factura, MovimientoCaja, Pago, Producto, Proveedor, Servicio, SolicitudServicio
from NoctisApp.services.facturas import crear_factura_servicio
from NoctisApp.services.finanzas import anular_factura, registrar_pago
from NoctisApp.services.ventas import crear_venta_directa


class FlujoFinancieroTests(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre="Ada", apellido="Lovelace", dni="12345678"
        )
        proveedor = Proveedor.objects.create(razon_social="Proveedor")
        self.producto = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Teclado",
            precio_lista=Decimal("100.00"),
            stock=5,
        )

    def abrir_caja(self):
        return Caja.objects.create(
            nombre="Caja principal",
            saldo_inicial=Decimal("0.00"),
            saldo_actual=Decimal("0.00"),
        )

    def test_venta_efectivo_es_atomica_y_actualiza_caja_una_vez(self):
        caja = self.abrir_caja()
        factura = crear_venta_directa(
            self.cliente, [(self.producto.pk, 2)], "Efectivo"
        )

        caja.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(factura.total, Decimal("242.00"))
        self.assertEqual(factura.estado, "pagada")
        self.assertEqual(caja.saldo_actual, Decimal("242.00"))
        self.assertEqual(self.producto.stock, 3)
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(MovimientoCaja.objects.count(), 1)

    def test_venta_efectivo_sin_caja_revierte_toda_la_operacion(self):
        with self.assertRaises(ValidationError):
            crear_venta_directa(self.cliente, [(self.producto.pk, 1)], "Efectivo")

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(Factura.objects.count(), 0)
        self.assertEqual(Pago.objects.count(), 0)

    def test_transferencia_no_modifica_el_efectivo(self):
        factura = crear_venta_directa(
            self.cliente, [(self.producto.pk, 1)], "Transferencia"
        )
        self.assertEqual(factura.estado, "pagada")
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(MovimientoCaja.objects.count(), 0)

    def test_pagos_parciales_controlan_el_estado(self):
        self.abrir_caja()
        factura = Factura.objects.create(
            id_cliente=self.cliente,
            punto_venta=1,
            nro_comprobante=10,
            subtotal=Decimal("100.00"),
            impuestos=Decimal("21.00"),
            total=Decimal("121.00"),
            estado="emitida",
        )
        registrar_pago(factura, Decimal("50.00"), "Efectivo")
        factura.refresh_from_db()
        self.assertEqual(factura.estado, "pendiente")
        self.assertEqual(factura.saldo_pendiente, Decimal("71.00"))

        registrar_pago(factura, Decimal("71.00"), "Efectivo")
        factura.refresh_from_db()
        self.assertEqual(factura.estado, "pagada")
        self.assertEqual(factura.saldo_pendiente, Decimal("0.00"))

    def test_anulacion_es_idempotente_y_revierte_caja_y_stock(self):
        caja = self.abrir_caja()
        factura = crear_venta_directa(
            self.cliente, [(self.producto.pk, 1)], "Efectivo"
        )
        anular_factura(factura)
        anular_factura(factura)

        caja.refresh_from_db()
        self.producto.refresh_from_db()
        factura.refresh_from_db()
        self.assertEqual(factura.estado, "anulada")
        self.assertEqual(caja.saldo_actual, Decimal("0.00"))
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(MovimientoCaja.objects.count(), 2)

    def test_pantallas_financieras_renderizan_con_el_contrato_actual(self):
        usuario = get_user_model().objects.create_superuser(
            username="tester", email="tester@example.com", password="clave-segura"
        )
        self.client.force_login(usuario)
        self.abrir_caja()
        factura = Factura.objects.create(
            id_cliente=self.cliente,
            punto_venta=1,
            nro_comprobante=20,
            subtotal=Decimal("100.00"),
            impuestos=Decimal("21.00"),
            total=Decimal("121.00"),
        )

        urls = [
            reverse("noctis:venta_directa"),
            reverse("noctis:movimientos_caja"),
            reverse("noctis:caja_list"),
            reverse("noctis:facturas_list"),
            reverse("noctis:facturas_detail", args=[factura.pk]),
            reverse("noctis:factura_pago", args=[factura.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_factura_de_solicitud_copia_el_servicio_y_calcula_totales(self):
        servicio = Servicio.objects.create(
            nombre="Diagnóstico", precio_base=Decimal("100.00")
        )
        solicitud = SolicitudServicio.objects.create(
            cliente=self.cliente,
            servicio=servicio,
            estado="Finalizado",
            observaciones="Diagnóstico completo",
        )
        factura = crear_factura_servicio(
            cliente=self.cliente,
            solicitud=solicitud,
            punto_venta=1,
            nro_comprobante=30,
        )
        self.assertEqual(factura.tipo, "servicio")
        self.assertEqual(factura.subtotal, Decimal("100.00"))
        self.assertEqual(factura.impuestos, Decimal("21.00"))
        self.assertEqual(factura.total, Decimal("121.00"))
        self.assertEqual(factura.items_servicio.count(), 1)
