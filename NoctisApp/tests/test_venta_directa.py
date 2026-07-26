from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from NoctisApp.models import (
    Caja,
    Cliente,
    Empleado,
    Factura,
    MovimientoCaja,
    MovimientoProducto,
    Pago,
    Producto,
    Proveedor,
)
from NoctisApp.services.ventas import crear_venta_directa


class CanvasEspia:
    instancias = []

    def __init__(self, response, pagesize):
        self.textos = []
        self.__class__.instancias.append(self)

    def setFont(self, *args):
        pass

    def drawString(self, x, y, texto):
        self.textos.append(str(texto))

    def drawRightString(self, x, y, texto):
        self.textos.append(str(texto))

    def line(self, *args):
        pass

    def showPage(self):
        pass

    def save(self):
        pass


class VentaDirectaTests(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre="Ada", apellido="Lovelace", dni="22333444"
        )
        self.proveedor = Proveedor.objects.create(razon_social="Proveedor ventas")
        self.producto = Producto.objects.create(
            id_proveedor=self.proveedor,
            nombre="Mouse demo",
            descripcion="Venta directa",
            precio_lista=Decimal("100.00"),
            stock=10,
        )

    def datos_credito(self, **cambios):
        datos = {
            "tipo_tarjeta": "Credito",
            "banco_emisor": "Banco Nacion",
            "marca_tarjeta": "Visa",
            "cuotas": "3",
            "porcentaje_recargo": "10.00",
            "referencia": "AUT-123",
        }
        datos.update(cambios)
        return datos

    def autenticar_admin(self):
        usuario = get_user_model().objects.create_superuser(
            username="admin-venta-cliente",
            email="admin-venta-cliente@example.com",
            password="clave-segura",
        )
        self.client.force_login(usuario)

    def datos_post_cliente_nuevo(self, **cambios):
        datos = {
            "modalidad_cliente": "nuevo",
            "producto": self.producto.pk,
            "cantidad": "1",
            "medio_pago": "Transferencia",
            "nuevo_cliente-nombre": "Grace",
            "nuevo_cliente-apellido": "Hopper",
            "nuevo_cliente-dni": "28765432",
            "nuevo_cliente-cuit": "20-12345678-6",
            "nuevo_cliente-email": "grace@example.com",
            "nuevo_cliente-telefono": "1123456789",
            "nuevo_cliente-direccion": "Calle Demo 123",
        }
        datos.update(cambios)
        return datos

    def test_un_producto_conserva_snapshot_precio_subtotal_y_un_movimiento(self):
        factura = crear_venta_directa(
            self.cliente, [(self.producto.pk, 2)], "Transferencia"
        )

        item = factura.items_producto.get()
        self.producto.refresh_from_db()
        self.assertEqual(item.id_producto, self.producto)
        self.assertEqual(item.descripcion, "Mouse demo")
        self.assertEqual(item.cantidad, Decimal("2"))
        self.assertEqual(item.precio_unitario, Decimal("100.00"))
        self.assertEqual(item.subtotal, Decimal("200.00"))
        self.assertEqual(factura.subtotal, Decimal("200.00"))
        self.assertEqual(factura.impuestos, Decimal("42.00"))
        self.assertEqual(factura.total, Decimal("242.00"))
        self.assertEqual(self.producto.stock, 8)
        self.assertEqual(
            MovimientoProducto.objects.filter(factura=factura, producto=self.producto).count(),
            1,
        )

    def test_iva_redondea_medio_centavo_igual_que_la_estimacion(self):
        producto = Producto.objects.create(
            id_proveedor=self.proveedor,
            nombre="Producto centavos",
            precio_lista=Decimal("0.50"),
            stock=1,
        )
        factura = crear_venta_directa(
            self.cliente, [(producto.pk, 1)], "Transferencia"
        )

        self.assertEqual(factura.impuestos, Decimal("0.11"))
        self.assertEqual(factura.total, Decimal("0.61"))

    def test_varios_productos_generan_un_renglon_y_movimiento_por_producto(self):
        segundo = Producto.objects.create(
            id_proveedor=self.proveedor,
            nombre="Teclado demo",
            precio_lista=Decimal("50.00"),
            stock=5,
        )
        factura = crear_venta_directa(
            self.cliente,
            [(self.producto.pk, 1), (segundo.pk, 2)],
            "Transferencia",
        )

        self.assertEqual(factura.items_producto.count(), 2)
        self.assertEqual(factura.movimientos_productos.count(), 2)
        self.assertEqual(
            sum(item.subtotal for item in factura.items_producto.all()), factura.subtotal
        )
        self.producto.refresh_from_db()
        segundo.refresh_from_db()
        self.assertEqual((self.producto.stock, segundo.stock), (9, 3))

    def test_modalidad_registrado_conserva_flujo_e_ignora_campos_nuevos(self):
        self.autenticar_admin()
        response = self.client.post(
            reverse("noctis:venta_directa"),
            {
                "modalidad_cliente": "registrado",
                "cliente": self.cliente.pk,
                "producto": self.producto.pk,
                "cantidad": "1",
                "medio_pago": "Transferencia",
                "nuevo_cliente-nombre": "No debe usarse",
                "nuevo_cliente-apellido": "Ignorado",
                "nuevo_cliente-dni": self.cliente.dni,
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Cliente.objects.count(), 1)
        factura = Factura.objects.get()
        self.assertEqual(factura.id_cliente, self.cliente)
        self.assertEqual(factura.cliente_nombre_snapshot, self.cliente.nombre)

    def test_cliente_nuevo_valido_se_crea_y_factura_conserva_snapshot(self):
        self.autenticar_admin()
        response = self.client.post(
            reverse("noctis:venta_directa"), self.datos_post_cliente_nuevo()
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Cliente.objects.count(), 2)
        cliente = Cliente.objects.get(dni="28765432")
        factura = Factura.objects.get()
        self.assertEqual(factura.id_cliente, cliente)
        self.assertEqual(factura.cliente_nombre_snapshot, "Grace")
        self.assertEqual(factura.cliente_apellido_snapshot, "Hopper")
        self.assertEqual(factura.cliente_cuit_snapshot, "20123456786")

        cliente.nombre = "Nombre editado"
        cliente.email = "editado@example.com"
        cliente.save(update_fields=["nombre", "email"])
        detalle = self.client.get(
            reverse("noctis:facturas_detail", args=[factura.pk])
        )
        self.assertContains(detalle, "Hopper, Grace")
        self.assertContains(detalle, "grace@example.com")
        self.assertNotContains(detalle, "Nombre editado")

    def test_dni_duplicado_no_crea_ningun_efecto_de_venta(self):
        self.autenticar_admin()
        response = self.client.post(
            reverse("noctis:venta_directa"),
            self.datos_post_cliente_nuevo(
                **{
                    "nuevo_cliente-dni": self.cliente.dni,
                    "nuevo_cliente-cuit": "",
                }
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ya existe un cliente con este DNI")
        self.assertContains(response, "Seleccione Cliente registrado")
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)

    def test_cuit_duplicado_con_distinto_formato_no_crea_venta(self):
        Cliente.objects.filter(pk=self.cliente.pk).update(cuit="20123456786")
        self.autenticar_admin()
        response = self.client.post(
            reverse("noctis:venta_directa"),
            self.datos_post_cliente_nuevo(
                **{
                    "nuevo_cliente-dni": "29876543",
                    "nuevo_cliente-cuit": "20-12345678-6",
                }
            ),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ya existe un cliente con este CUIT")
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_falla_posterior_a_crear_cliente_revierte_y_preserva_datos(self):
        self.autenticar_admin()
        response = self.client.post(
            reverse("noctis:venta_directa"),
            self.datos_post_cliente_nuevo(medio_pago="Efectivo"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No hay una caja abierta")
        self.assertContains(response, 'value="Grace"')
        self.assertContains(response, 'value="28765432"')
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)

    def test_modalidad_nuevo_rechaza_cliente_registrado_manipulado(self):
        self.autenticar_admin()
        datos = self.datos_post_cliente_nuevo(cliente=self.cliente.pk)
        response = self.client.post(reverse("noctis:venta_directa"), datos)

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "No seleccione un cliente registrado cuando la modalidad es Cliente nuevo.",
        )
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_efectivo_actualiza_caja_una_sola_vez(self):
        caja = Caja.objects.create(
            nombre="Caja ventas", saldo_inicial=Decimal("0"), saldo_actual=Decimal("0")
        )
        factura = crear_venta_directa(self.cliente, [(self.producto.pk, 1)], "Efectivo")

        caja.refresh_from_db()
        self.assertEqual(caja.saldo_actual, Decimal("121.00"))
        self.assertEqual(MovimientoCaja.objects.filter(pago__id_factura=factura).count(), 1)

    def test_debito_normaliza_cuotas_y_recargo_y_no_modifica_caja(self):
        pago = crear_venta_directa(
            self.cliente,
            [(self.producto.pk, 1)],
            "Tarjeta",
            datos_tarjeta=self.datos_credito(
                tipo_tarjeta="Debito", cuotas="12", porcentaje_recargo="50"
            ),
        ).pagos.get()

        self.assertEqual(pago.cuotas, 1)
        self.assertEqual(pago.porcentaje_recargo, Decimal("0.00"))
        self.assertEqual(pago.importe_base, Decimal("121.00"))
        self.assertEqual(pago.importe_recargo, Decimal("0.00"))
        self.assertEqual(pago.total_cobrado, Decimal("121.00"))
        self.assertEqual(pago.importe_por_cuota, Decimal("121.00"))
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_credito_calcula_recargo_con_decimal_y_conserva_snapshot(self):
        pago = crear_venta_directa(
            self.cliente,
            [(self.producto.pk, 1)],
            "Tarjeta",
            datos_tarjeta=self.datos_credito(porcentaje_recargo="10,00"),
        ).pagos.get()

        self.assertIsInstance(pago.total_cobrado, Decimal)
        self.assertEqual(pago.importe_base, Decimal("121.00"))
        self.assertEqual(pago.importe_recargo, Decimal("12.10"))
        self.assertEqual(pago.total_cobrado, Decimal("133.10"))
        self.assertEqual(pago.importe_por_cuota, Decimal("44.37"))
        self.assertEqual(pago.banco_emisor, "Banco Nacion")
        self.assertEqual(pago.marca_tarjeta, "Visa")
        self.assertEqual(pago.referencia, "AUT-123")
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_tarjeta_requiere_datos_y_efectivo_rechaza_datos_contradictorios(self):
        with self.assertRaises(ValidationError):
            crear_venta_directa(
                self.cliente,
                [(self.producto.pk, 1)],
                "Tarjeta",
                datos_tarjeta=self.datos_credito(banco_emisor=""),
            )
        with self.assertRaises(ValidationError):
            crear_venta_directa(
                self.cliente,
                [(self.producto.pk, 1)],
                "Efectivo",
                datos_tarjeta=self.datos_credito(),
            )

        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 10)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())

    def test_no_existen_campos_para_datos_sensibles(self):
        campos = {campo.name for campo in Pago._meta.get_fields()}
        for nombre in ("numero_tarjeta", "cvv", "vencimiento", "nombre_impreso"):
            self.assertNotIn(nombre, campos)

    def test_formulario_serializa_precio_con_punto_y_permisos(self):
        url = reverse("noctis:venta_directa")
        self.assertEqual(self.client.get(url).status_code, 302)

        usuario_tecnico = get_user_model().objects.create_user(
            username="tecnico-venta", password="clave-segura"
        )
        Empleado.objects.create(
            nombre="Teco",
            apellido="Prueba",
            dni="33444555",
            email="tecnico-venta@example.com",
            rol="Técnico",
            usuario=usuario_tecnico,
        )
        self.client.force_login(usuario_tecnico)
        self.assertEqual(self.client.get(url).status_code, 403)

        usuario_ventas = get_user_model().objects.create_user(
            username="ventas-prueba", password="clave-segura"
        )
        Empleado.objects.create(
            nombre="Venta",
            apellido="Prueba",
            dni="44555666",
            email="ventas-prueba@example.com",
            rol="Ventas",
            usuario=usuario_ventas,
        )
        self.client.force_login(usuario_ventas)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-precio="100.00"')
        self.assertContains(response, "numeroDecimal")

    def test_post_credito_valida_y_persiste_en_servidor(self):
        usuario = get_user_model().objects.create_user(
            username="vendedor-post", password="clave-segura"
        )
        Empleado.objects.create(
            nombre="Venta",
            apellido="Post",
            dni="55666777",
            email="vendedor-post@example.com",
            rol="Ventas",
            usuario=usuario,
        )
        self.client.force_login(usuario)
        response = self.client.post(
            reverse("noctis:venta_directa"),
            {
                "modalidad_cliente": "registrado",
                "cliente": self.cliente.pk,
                "producto": self.producto.pk,
                "cantidad": "1",
                "medio_pago": "Tarjeta",
                "tipo_tarjeta": "Credito",
                "banco_emisor": "Banco Galicia",
                "marca_tarjeta": "Mastercard",
                "cuotas": "6",
                "porcentaje_recargo": "5.50",
                "referencia_tarjeta": "WEB-456",
            },
        )

        self.assertEqual(response.status_code, 302)
        pago = Pago.objects.get()
        self.assertEqual(pago.cuotas, 6)
        self.assertEqual(pago.total_cobrado, Decimal("127.66"))

    @patch("NoctisApp.views.factura_views.canvas.Canvas", CanvasEspia)
    def test_pdf_muestra_producto_fecha_original_local_y_denominacion_correcta(self):
        factura = crear_venta_directa(
            self.cliente,
            [(self.producto.pk, 1)],
            "Tarjeta",
            datos_tarjeta=self.datos_credito(),
        )
        Factura.objects.filter(pk=factura.pk).update(
            fecha=datetime(2026, 7, 21, 16, 18, tzinfo=dt_timezone.utc)
        )
        usuario = get_user_model().objects.create_superuser(
            username="pdf-admin", email="pdf@example.com", password="clave-segura"
        )
        self.client.force_login(usuario)
        CanvasEspia.instancias.clear()

        response = self.client.get(reverse("noctis:factura_pdf", args=[factura.pk]))

        self.assertEqual(response.status_code, 200)
        textos = "\n".join(CanvasEspia.instancias[-1].textos)
        self.assertIn("Noctis Aeternum - Comprobante de venta", textos)
        self.assertNotIn("Factura Electrónica", textos)
        self.assertIn("Fecha de emisión: 21/07/2026 13:18", textos)
        self.assertIn("Mouse demo x1", textos)
        self.assertIn("Tarjeta Crédito", textos)
        self.assertIn("total cobrado $133.10", textos)
