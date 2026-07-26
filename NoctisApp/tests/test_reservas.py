from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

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
    Reserva,
    SenaReserva,
)
from NoctisApp.services.productos import stock_disponible_producto
from NoctisApp.services.reservas import (
    asociar_producto_recibido,
    cancelar_reserva,
    convertir_reserva,
    crear_reserva,
    resolver_sena_reserva,
    vencer_reservas,
)
from NoctisApp.services.ventas import crear_venta_directa


class ReservaTests(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre="Ada",
            apellido="Lovelace",
            dni="22333444",
            email="ada@example.com",
            telefono="1123456789",
        )
        proveedor = Proveedor.objects.create(razon_social="Proveedor reservas")
        self.producto = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Producto reservado",
            precio_lista=Decimal("100.00"),
            stock=5,
        )
        self.fecha_limite = timezone.localdate() + timedelta(days=5)

    def crear(self, **cambios):
        datos = {
            "cliente": self.cliente,
            "crear_cliente": False,
            "producto": self.producto,
            "producto_descripcion": "Producto reservado",
            "origen": "PRODUCTO_FISICO",
            "cantidad": 1,
            "precio_referencia": Decimal("100.00"),
            "fecha_limite": self.fecha_limite,
        }
        datos.update(cambios)
        return crear_reserva(**datos)

    def datos_tarjeta(self):
        return {
            "tipo_tarjeta": "Credito",
            "banco_emisor": "Banco Nacion",
            "marca_tarjeta": "Visa",
            "cuotas": 3,
            "porcentaje_recargo": Decimal("10.00"),
        }

    def autenticar(self, rol="Administrador", username="usuario-reservas"):
        usuario = get_user_model().objects.create_user(
            username=username, password="clave-segura"
        )
        Empleado.objects.create(
            nombre="Usuario",
            apellido="Reserva",
            dni=str(30000000 + get_user_model().objects.count()),
            email=f"{username}@example.com",
            rol=rol,
            usuario=usuario,
        )
        self.client.force_login(usuario)
        return usuario

    def test_creacion_con_cliente_registrado(self):
        reserva = self.crear()
        self.assertEqual(reserva.cliente, self.cliente)
        self.assertEqual(reserva.estado, "PENDIENTE")

    def test_creacion_con_cliente_nuevo_es_atomica(self):
        nuevo = Cliente(
            nombre="Grace",
            apellido="Hopper",
            dni="28765432",
            email="grace@example.com",
            telefono="1122223333",
        )
        reserva = self.crear(cliente=nuevo, crear_cliente=True)
        self.assertEqual(Cliente.objects.count(), 2)
        self.assertEqual(reserva.cliente.dni, "28765432")

    def test_cliente_nuevo_se_revierte_si_falla_reserva(self):
        nuevo = Cliente(
            nombre="Grace",
            apellido="Hopper",
            dni="28765432",
            email="grace@example.com",
            telefono="1122223333",
        )
        with self.assertRaises(ValidationError):
            self.crear(cliente=nuevo, crear_cliente=True, cantidad=99)
        self.assertEqual(Cliente.objects.count(), 1)
        self.assertFalse(Reserva.objects.exists())

    def test_formulario_crea_reserva_con_cliente_nuevo(self):
        usuario = get_user_model().objects.create_superuser(
            username="admin-form-reserva",
            email="admin-form@example.com",
            password="clave-segura",
        )
        self.client.force_login(usuario)
        response = self.client.post(
            reverse("noctis:reservas_create"),
            {
                "modalidad_cliente": "nuevo",
                "producto": self.producto.pk,
                "producto_nombre_snapshot": "Producto reservado",
                "origen": "PRODUCTO_FISICO",
                "cantidad": "1",
                "precio_referencia": "100.00",
                "fecha_limite": self.fecha_limite.isoformat(),
                "nuevo_cliente-nombre": "Katherine",
                "nuevo_cliente-apellido": "Johnson",
                "nuevo_cliente-dni": "29876543",
                "nuevo_cliente-cuit": "",
                "nuevo_cliente-email": "katherine@example.com",
                "nuevo_cliente-telefono": "1133334444",
                "nuevo_cliente-direccion": "Dirección demo",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Cliente.objects.filter(dni="29876543").exists())
        self.assertEqual(Reserva.objects.get().cliente.dni, "29876543")

    def test_producto_fisico_compromete_disponibilidad_sin_movimiento(self):
        self.crear(cantidad=2)
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(stock_disponible_producto(self.producto), 3)
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_no_permite_sobre_reserva(self):
        self.crear(cantidad=4)
        with self.assertRaises(ValidationError):
            self.crear(cantidad=2)
        self.assertEqual(Reserva.objects.count(), 1)

    def test_venta_directa_respeta_stock_comprometido(self):
        self.crear(cantidad=4)
        with self.assertRaisesMessage(ValidationError, "Disponible no comprometido: 1"):
            crear_venta_directa(
                self.cliente, [(self.producto.pk, 2)], "Transferencia"
            )
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 5)
        self.assertFalse(Factura.objects.exists())

    def test_tienda_online_no_compromete_ni_descuenta_stock(self):
        reserva = self.crear(origen="TIENDA_ONLINE", cantidad=8)
        self.producto.refresh_from_db()
        self.assertEqual(reserva.origen, "TIENDA_ONLINE")
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(stock_disponible_producto(self.producto), 5)
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_preventa_sin_producto_no_descuenta_stock(self):
        reserva = self.crear(
            origen="PREVENTA",
            producto=None,
            producto_descripcion="Próximo lanzamiento",
            cantidad=10,
        )
        self.assertIsNone(reserva.producto)
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_sena_efectivo_modifica_caja_una_vez(self):
        caja = Caja.objects.create(
            nombre="Caja reserva", saldo_inicial=0, saldo_actual=0
        )
        reserva = self.crear(
            datos_sena={"monto": "20", "medio": "Efectivo"}
        )
        convertir_reserva(reserva, medio_saldo="Transferencia")
        caja.refresh_from_db()
        self.assertEqual(caja.saldo_actual, Decimal("20.00"))
        self.assertEqual(MovimientoCaja.objects.filter(sena_reserva=reserva.sena).count(), 1)

    def test_sena_tarjeta_conserva_datos_y_no_modifica_caja(self):
        reserva = self.crear(
            datos_sena={
                "monto": "20",
                "medio": "Tarjeta",
                "referencia": "RES-AUT",
                "datos_tarjeta": self.datos_tarjeta(),
            }
        )
        sena = reserva.sena
        self.assertEqual(sena.total_cobrado, Decimal("22.00"))
        self.assertEqual(sena.banco_emisor, "Banco Nacion")
        self.assertFalse(MovimientoCaja.objects.exists())

    def test_cancelacion_libera_stock_y_conserva_sena(self):
        reserva = self.crear(
            cantidad=3,
            datos_sena={"monto": "20", "medio": "Transferencia"},
        )
        self.assertEqual(stock_disponible_producto(self.producto), 2)
        cancelar_reserva(
            reserva,
            "Cliente desistió",
            resolucion_sena="PENDIENTE",
        )
        reserva.refresh_from_db()
        reserva.sena.refresh_from_db()
        self.assertEqual(reserva.estado, "CANCELADA")
        self.assertEqual(reserva.sena.resolucion, "PENDIENTE")
        self.assertEqual(stock_disponible_producto(self.producto), 5)
        self.assertTrue(SenaReserva.objects.filter(reserva=reserva).exists())

    def test_vencimiento_es_idempotente_y_libera_stock(self):
        reserva = self.crear(cantidad=2)
        Reserva.objects.filter(pk=reserva.pk).update(
            fecha_limite=timezone.localdate() - timedelta(days=1)
        )
        self.assertEqual(vencer_reservas(), (1, 0))
        self.assertEqual(vencer_reservas(), (0, 0))
        reserva.refresh_from_db()
        self.assertEqual(reserva.estado, "VENCIDA")
        self.assertEqual(stock_disponible_producto(self.producto), 5)

    def test_conversion_genera_una_factura_y_reintento_no_duplica(self):
        reserva = self.crear()
        factura, creada = convertir_reserva(reserva, medio_saldo="Transferencia")
        segunda, creada_segunda = convertir_reserva(
            reserva, medio_saldo="Transferencia"
        )
        self.assertTrue(creada)
        self.assertFalse(creada_segunda)
        self.assertEqual(factura, segunda)
        self.assertEqual(Factura.objects.count(), 1)
        self.assertEqual(Pago.objects.count(), 1)

    def test_sena_se_imputa_y_saldo_cancela_factura(self):
        reserva = self.crear(
            datos_sena={"monto": "20", "medio": "Transferencia"}
        )
        factura, _ = convertir_reserva(reserva, medio_saldo="Transferencia")
        self.assertEqual(factura.estado, "pagada")
        self.assertEqual(factura.total, Decimal("121.00"))
        self.assertEqual(factura.pagos.count(), 2)
        self.assertEqual(factura.total_pagado, Decimal("121.00"))
        reserva.sena.refresh_from_db()
        self.assertEqual(reserva.sena.resolucion, "APLICADA")

    def test_conversion_no_descuenta_stock_dos_veces(self):
        reserva = self.crear(cantidad=2)
        factura, _ = convertir_reserva(reserva, medio_saldo="Transferencia")
        self.producto.refresh_from_db()
        self.assertEqual(self.producto.stock, 3)
        self.assertEqual(MovimientoProducto.objects.filter(factura=factura).count(), 1)
        self.assertEqual(stock_disponible_producto(self.producto), 3)

    def test_online_o_preventa_sin_stock_no_convierte(self):
        Producto.objects.filter(pk=self.producto.pk).update(stock=0)
        reserva = self.crear(origen="TIENDA_ONLINE")
        with self.assertRaisesMessage(ValidationError, "debe estar recibido"):
            convertir_reserva(reserva, medio_saldo="Transferencia")
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_falla_en_pago_revierte_conversion_completa(self):
        reserva = self.crear()
        with self.assertRaisesMessage(ValidationError, "No hay una caja abierta"):
            convertir_reserva(reserva, medio_saldo="Efectivo")
        reserva.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(reserva.estado, "PENDIENTE")
        self.assertEqual(self.producto.stock, 5)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_snapshots_no_cambian_al_editar_cliente_o_producto(self):
        reserva = self.crear()
        Producto.objects.filter(pk=self.producto.pk).update(nombre="Nombre cambiado")
        Cliente.objects.filter(pk=self.cliente.pk).update(nombre="Nombre cambiado")
        reserva.refresh_from_db()
        self.assertEqual(reserva.producto_nombre_snapshot, "Producto reservado")
        self.assertEqual(reserva.cliente_nombre_snapshot, "Ada")

    def test_permisos_302_403_200(self):
        url = reverse("noctis:reservas_list")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.autenticar("Técnico", "tecnico-reservas")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.autenticar("Ventas", "ventas-reservas")
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_pantallas_listado_alta_y_detalle_renderizan(self):
        reserva = self.crear()
        admin = get_user_model().objects.create_superuser(
            username="admin-pantallas-reservas",
            email="admin-pantallas@example.com",
            password="clave-segura",
        )
        self.client.force_login(admin)
        for url in (
            reverse("noctis:reservas_list"),
            reverse("noctis:reservas_create"),
            reverse("noctis:reservas_detail", args=[reserva.pk]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_acciones_sensibles_rechazan_get_y_vendedor_no_cancela(self):
        reserva = self.crear()
        self.autenticar("Ventas", "vendedor-acciones")
        self.assertEqual(
            self.client.get(reverse("noctis:reservas_convertir", args=[reserva.pk])).status_code,
            405,
        )
        self.assertEqual(
            self.client.post(
                reverse("noctis:reservas_cancelar", args=[reserva.pk]),
                {"motivo": "No autorizado"},
            ).status_code,
            403,
        )
        self.client.logout()
        admin = get_user_model().objects.create_superuser(
            username="admin-acciones",
            email="admin-acciones@example.com",
            password="clave-segura",
        )
        self.client.force_login(admin)
        self.assertEqual(
            self.client.get(reverse("noctis:reservas_cancelar", args=[reserva.pk])).status_code,
            405,
        )

    def test_producto_inactivo_en_conversion_muestra_error_sin_efectos(self):
        reserva = self.crear(origen="TIENDA_ONLINE")
        Producto.objects.filter(pk=self.producto.pk).update(activo=False)
        admin = get_user_model().objects.create_superuser(
            username="admin-producto-inactivo",
            email="admin-producto-inactivo@example.com",
            password="clave-segura",
        )
        self.client.force_login(admin)

        response = self.client.post(
            reverse("noctis:reservas_convertir", args=[reserva.pk]),
            {"medio_saldo": "Transferencia"},
        )

        reserva.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "El producto asociado está inactivo y no puede utilizarse "
            "para convertir la reserva.",
        )
        self.assertEqual(reserva.estado, "PENDIENTE")
        self.assertEqual(self.producto.stock, 5)
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_online_y_preventa_asocian_producto_sin_efectos_operativos(self):
        for origen in ("TIENDA_ONLINE", "PREVENTA"):
            with self.subTest(origen=origen):
                reserva = self.crear(
                    origen=origen,
                    producto=None,
                    producto_descripcion=f"Pendiente {origen}",
                    cantidad=2,
                )
                stock_inicial = self.producto.stock
                movimientos_iniciales = MovimientoProducto.objects.count()

                asociar_producto_recibido(
                    reserva=reserva,
                    producto=self.producto,
                )

                reserva.refresh_from_db()
                self.producto.refresh_from_db()
                self.assertEqual(reserva.producto, self.producto)
                self.assertEqual(self.producto.stock, stock_inicial)
                self.assertEqual(stock_disponible_producto(self.producto), stock_inicial)
                self.assertEqual(
                    MovimientoProducto.objects.count(),
                    movimientos_iniciales,
                )
                self.assertFalse(Factura.objects.exists())
                self.assertFalse(Pago.objects.exists())
                self.assertFalse(MovimientoCaja.objects.exists())

    def test_asociacion_rechaza_producto_inactivo_o_sin_stock(self):
        proveedor = self.producto.id_proveedor
        inactivo = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Producto inactivo asociación",
            precio_lista=Decimal("100.00"),
            stock=5,
            activo=False,
        )
        insuficiente = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Producto insuficiente asociación",
            precio_lista=Decimal("100.00"),
            stock=1,
        )
        reserva_inactiva = self.crear(
            origen="TIENDA_ONLINE",
            producto=None,
            producto_descripcion="Pendiente inactivo",
        )
        reserva_insuficiente = self.crear(
            origen="PREVENTA",
            producto=None,
            producto_descripcion="Pendiente insuficiente",
            cantidad=2,
        )

        with self.assertRaisesMessage(ValidationError, "está inactivo"):
            asociar_producto_recibido(
                reserva=reserva_inactiva,
                producto=inactivo,
            )
        with self.assertRaisesMessage(ValidationError, "disponibilidad suficiente"):
            asociar_producto_recibido(
                reserva=reserva_insuficiente,
                producto=insuficiente,
            )

        reserva_inactiva.refresh_from_db()
        reserva_insuficiente.refresh_from_db()
        self.assertIsNone(reserva_inactiva.producto)
        self.assertIsNone(reserva_insuficiente.producto)
        self.assertEqual(inactivo.stock, 5)
        self.assertEqual(insuficiente.stock, 1)
        self.assertFalse(MovimientoProducto.objects.exists())
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())

    def test_asociacion_rechaza_reserva_fisica_y_reemplazo_silencioso(self):
        proveedor = self.producto.id_proveedor
        reemplazo = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Producto reemplazo asociación",
            precio_lista=Decimal("100.00"),
            stock=5,
        )
        fisica = self.crear()
        online_asociada = self.crear(origen="TIENDA_ONLINE")

        with self.assertRaisesMessage(ValidationError, "tienda online o preventa"):
            asociar_producto_recibido(reserva=fisica, producto=reemplazo)
        with self.assertRaisesMessage(ValidationError, "ya tiene un producto asociado"):
            asociar_producto_recibido(
                reserva=online_asociada,
                producto=reemplazo,
            )

        fisica.refresh_from_db()
        online_asociada.refresh_from_db()
        self.assertEqual(fisica.producto, self.producto)
        self.assertEqual(online_asociada.producto, self.producto)
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(reemplazo.stock, 5)
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_asociacion_rechaza_estados_finales(self):
        proveedor = self.producto.id_proveedor
        candidato = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Producto estados asociación",
            precio_lista=Decimal("100.00"),
            stock=10,
        )
        cancelada = self.crear(
            origen="TIENDA_ONLINE",
            producto=None,
            producto_descripcion="Pendiente cancelada",
        )
        cancelar_reserva(cancelada, "Cancelación de prueba")

        vencida = self.crear(
            origen="PREVENTA",
            producto=None,
            producto_descripcion="Pendiente vencida",
        )
        Reserva.objects.filter(pk=vencida.pk).update(
            fecha_limite=timezone.localdate() - timedelta(days=1)
        )
        vencer_reservas()

        convertida = self.crear(origen="TIENDA_ONLINE")
        convertir_reserva(convertida, medio_saldo="Transferencia")
        conteos_antes = (
            Factura.objects.count(),
            Pago.objects.count(),
            MovimientoProducto.objects.count(),
        )

        for reserva in (cancelada, vencida, convertida):
            with self.subTest(estado=reserva.estado):
                with self.assertRaisesMessage(
                    ValidationError,
                    "pendiente o confirmada",
                ):
                    asociar_producto_recibido(
                        reserva=reserva,
                        producto=candidato,
                    )

        cancelada.refresh_from_db()
        vencida.refresh_from_db()
        convertida.refresh_from_db()
        self.assertEqual(cancelada.estado, "CANCELADA")
        self.assertEqual(vencida.estado, "VENCIDA")
        self.assertEqual(convertida.estado, "CONVERTIDA")
        self.assertIsNone(cancelada.producto)
        self.assertIsNone(vencida.producto)
        self.assertEqual(
            (
                Factura.objects.count(),
                Pago.objects.count(),
                MovimientoProducto.objects.count(),
            ),
            conteos_antes,
        )

    def test_asociacion_es_solo_post_y_respeta_permisos(self):
        reserva = self.crear(
            origen="TIENDA_ONLINE",
            producto=None,
            producto_descripcion="Pendiente permisos",
        )
        url = reverse("noctis:reservas_asociar_producto", args=[reserva.pk])

        self.assertEqual(
            self.client.post(url, {"producto": self.producto.pk}).status_code,
            302,
        )
        self.autenticar("Técnico", "tecnico-asociar")
        self.assertEqual(
            self.client.post(url, {"producto": self.producto.pk}).status_code,
            403,
        )
        self.client.logout()
        self.autenticar("Ventas", "ventas-get-asociar")
        self.assertEqual(self.client.get(url).status_code, 405)
        reserva.refresh_from_db()
        self.assertIsNone(reserva.producto)
        self.client.logout()

        for rol in ("Administrador", "Encargado", "Ventas"):
            with self.subTest(rol=rol):
                reserva_rol = self.crear(
                    origen="PREVENTA",
                    producto=None,
                    producto_descripcion=f"Pendiente {rol}",
                )
                self.autenticar(rol, f"{rol.lower()}-asociar")
                response = self.client.post(
                    reverse(
                        "noctis:reservas_asociar_producto",
                        args=[reserva_rol.pk],
                    ),
                    {"producto": self.producto.pk},
                    follow=True,
                )
                reserva_rol.refresh_from_db()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(reserva_rol.producto, self.producto)
                self.client.logout()

    def test_detalle_filtra_productos_y_muestra_asociacion(self):
        proveedor = self.producto.id_proveedor
        insuficiente = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="No debe aparecer insuficiente",
            precio_lista=Decimal("100.00"),
            stock=1,
        )
        inactivo = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="No debe aparecer inactivo",
            precio_lista=Decimal("100.00"),
            stock=10,
            activo=False,
        )
        reserva = self.crear(
            origen="TIENDA_ONLINE",
            producto=None,
            producto_descripcion="Pendiente selector",
            cantidad=2,
        )
        admin = get_user_model().objects.create_superuser(
            username="admin-selector-asociar",
            email="admin-selector-asociar@example.com",
            password="clave-segura",
        )
        self.client.force_login(admin)
        detalle_url = reverse("noctis:reservas_detail", args=[reserva.pk])

        response = self.client.get(detalle_url)
        self.assertContains(response, "Asociar producto recibido")
        self.assertContains(response, self.producto.nombre)
        self.assertContains(response, "stock físico: 5; disponible: 5")
        self.assertNotContains(response, insuficiente.nombre)
        self.assertNotContains(response, inactivo.nombre)

        response = self.client.post(
            reverse("noctis:reservas_asociar_producto", args=[reserva.pk]),
            {"producto": self.producto.pk},
            follow=True,
        )
        reserva.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(reserva.producto, self.producto)
        self.assertContains(response, "Stock físico: 5")
        self.assertNotContains(response, "Asociar producto recibido")

    def test_conversion_funciona_despues_de_asociar_producto(self):
        reserva = self.crear(
            origen="TIENDA_ONLINE",
            producto=None,
            producto_descripcion="Pendiente conversión",
            cantidad=2,
        )
        asociar_producto_recibido(
            reserva=reserva,
            producto=self.producto,
        )

        factura, creada = convertir_reserva(
            reserva,
            medio_saldo="Transferencia",
        )

        reserva.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertTrue(creada)
        self.assertEqual(reserva.estado, "CONVERTIDA")
        self.assertEqual(factura.estado, "pagada")
        self.assertEqual(self.producto.stock, 3)
        movimiento = MovimientoProducto.objects.get(factura=factura)
        self.assertEqual(movimiento.cantidad, 2)
        self.assertEqual(movimiento.stock_anterior, 5)
        self.assertEqual(movimiento.stock_posterior, 3)

    def test_falla_durante_asociacion_revierte_cambio(self):
        reserva = self.crear(
            origen="PREVENTA",
            producto=None,
            producto_descripcion="Pendiente rollback",
        )
        guardar_original = Reserva.save

        def guardar_y_fallar(instancia, *args, **kwargs):
            guardar_original(instancia, *args, **kwargs)
            raise ValidationError("Falla controlada durante la asociación.")

        with patch.object(Reserva, "save", new=guardar_y_fallar):
            with self.assertRaisesMessage(
                ValidationError,
                "Falla controlada durante la asociación.",
            ):
                asociar_producto_recibido(
                    reserva=reserva,
                    producto=self.producto,
                )

        reserva.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertIsNone(reserva.producto)
        self.assertEqual(self.producto.stock, 5)
        self.assertFalse(MovimientoProducto.objects.exists())
        self.assertFalse(Factura.objects.exists())
        self.assertFalse(Pago.objects.exists())


class ResolucionSenaTests(TestCase):
    def setUp(self):
        self.cliente = Cliente.objects.create(
            nombre="Cliente",
            apellido="Resolución",
            dni="33444555",
            email="resolucion@example.com",
        )
        proveedor = Proveedor.objects.create(razon_social="Proveedor resolución")
        self.producto = Producto.objects.create(
            id_proveedor=proveedor,
            nombre="Producto resolución",
            precio_lista=Decimal("100.00"),
            stock=5,
        )
        self.caja = Caja.objects.create(
            nombre="Caja resolución",
            saldo_inicial=Decimal("1000.00"),
            saldo_actual=Decimal("1000.00"),
        )
        self.fecha_limite = timezone.localdate() + timedelta(days=5)
        self.admin = get_user_model().objects.create_superuser(
            username="admin-resolucion",
            email="admin-resolucion@example.com",
            password="clave-segura",
        )

    def crear(self, *, medio=None, cantidad=1):
        datos_sena = None
        if medio:
            datos_sena = {
                "monto": Decimal("20.00"),
                "medio": medio,
                "referencia": f"ORIGINAL-{medio.upper()}",
            }
            if medio == "Tarjeta":
                datos_sena["datos_tarjeta"] = {
                    "tipo_tarjeta": "Credito",
                    "banco_emisor": "Banco Nacion",
                    "marca_tarjeta": "Visa",
                    "cuotas": 3,
                    "porcentaje_recargo": Decimal("10.00"),
                }
        return crear_reserva(
            cliente=self.cliente,
            crear_cliente=False,
            producto=self.producto,
            producto_descripcion="Producto resolución",
            origen="PRODUCTO_FISICO",
            cantidad=cantidad,
            precio_referencia=Decimal("100.00"),
            fecha_limite=self.fecha_limite,
            datos_sena=datos_sena,
        )

    def autenticar(self, rol, username):
        usuario = get_user_model().objects.create_user(
            username=username,
            email=f"{username}@example.com",
            password="clave-segura",
        )
        Empleado.objects.create(
            nombre="Usuario",
            apellido="Resolución",
            dni=str(40000000 + get_user_model().objects.count()),
            email=f"{username}@example.com",
            rol=rol,
            usuario=usuario,
        )
        self.client.force_login(usuario)
        return usuario

    def test_cancelacion_sin_sena_no_crea_efectos_financieros(self):
        reserva = self.crear()

        cancelar_reserva(reserva, "Cancelación sin seña")

        reserva.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(reserva.estado, "CANCELADA")
        self.assertEqual(reserva.resolucion_sena, "SIN_SENA")
        self.assertEqual(self.producto.stock, 5)
        self.assertFalse(SenaReserva.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_cancelacion_devuelve_efectivo_con_un_solo_egreso(self):
        reserva = self.crear(medio="Efectivo")
        self.caja.refresh_from_db()
        self.assertEqual(self.caja.saldo_actual, Decimal("1020.00"))

        cancelar_reserva(
            reserva,
            "Cliente desistió",
            resolucion_sena="DEVUELTA",
            usuario=self.admin,
            importe_devuelto=Decimal("20.00"),
            medio_devolucion="Efectivo",
            motivo_resolucion="Devolución total autorizada",
        )

        reserva.refresh_from_db()
        sena = reserva.sena
        sena.refresh_from_db()
        self.caja.refresh_from_db()
        self.assertEqual(reserva.estado, "CANCELADA")
        self.assertEqual(sena.resolucion, "DEVUELTA")
        self.assertEqual(sena.importe_devuelto, Decimal("20.00"))
        self.assertEqual(sena.medio_devolucion, "Efectivo")
        self.assertEqual(sena.resuelto_por, self.admin)
        self.assertIsNotNone(sena.fecha_resolucion)
        self.assertEqual(self.caja.saldo_actual, Decimal("1000.00"))
        self.assertEqual(MovimientoCaja.objects.filter(tipo="egreso").count(), 1)
        devolucion = MovimientoCaja.objects.get(tipo="egreso")
        self.assertEqual(devolucion.devolucion_sena_reserva, sena)
        self.assertEqual(devolucion.reverso_de, sena.movimiento_caja)
        self.assertFalse(MovimientoProducto.objects.exists())

        with self.assertRaisesMessage(ValidationError, "resolución definitiva"):
            resolver_sena_reserva(
                reserva=reserva,
                resolucion="DEVUELTA",
                usuario=self.admin,
                importe_devuelto=Decimal("20.00"),
                medio_devolucion="Efectivo",
                motivo_resolucion="Segundo intento",
            )
        self.assertEqual(MovimientoCaja.objects.filter(tipo="egreso").count(), 1)

    def test_devoluciones_no_efectivas_no_modifican_caja(self):
        for medio in ("Transferencia", "Tarjeta"):
            with self.subTest(medio=medio):
                reserva = self.crear(medio=medio)
                saldo_inicial = self.caja.saldo_actual

                cancelar_reserva(
                    reserva,
                    f"Cancelación {medio}",
                    resolucion_sena="DEVUELTA",
                    usuario=self.admin,
                    importe_devuelto=Decimal("20.00"),
                    medio_devolucion=medio,
                    referencia_devolucion=f"DEVOLUCION-{medio.upper()}",
                    motivo_resolucion="Devolución no efectiva autorizada",
                )

                reserva.sena.refresh_from_db()
                self.caja.refresh_from_db()
                self.assertEqual(reserva.sena.resolucion, "DEVUELTA")
                self.assertEqual(reserva.sena.medio_devolucion, medio)
                self.assertEqual(
                    reserva.sena.referencia_devolucion,
                    f"DEVOLUCION-{medio.upper()}",
                )
                self.assertEqual(self.caja.saldo_actual, saldo_inicial)
                self.assertFalse(MovimientoCaja.objects.exists())

    def test_retencion_y_pendiente_no_modifican_caja(self):
        retenida = self.crear(medio="Transferencia")
        cancelar_reserva(
            retenida,
            "Cancelación retenida",
            resolucion_sena="RETENIDA",
            usuario=self.admin,
            motivo_resolucion="Política comercial aceptada",
        )
        retenida.sena.refresh_from_db()
        self.assertEqual(retenida.sena.resolucion, "RETENIDA")
        self.assertEqual(
            retenida.sena.motivo_resolucion,
            "Política comercial aceptada",
        )

        pendiente = self.crear(medio="Transferencia")
        cancelar_reserva(
            pendiente,
            "Cancelación pendiente",
            resolucion_sena="PENDIENTE",
            usuario=self.admin,
            motivo_resolucion="Requiere revisión administrativa",
        )
        pendiente.sena.refresh_from_db()
        self.caja.refresh_from_db()
        self.assertEqual(pendiente.sena.resolucion, "PENDIENTE")
        self.assertIsNotNone(pendiente.sena.fecha_resolucion)
        self.assertEqual(self.caja.saldo_actual, Decimal("1000.00"))
        self.assertFalse(MovimientoCaja.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_importe_excesivo_revierte_cancelacion_completa(self):
        reserva = self.crear(medio="Transferencia")

        with self.assertRaisesMessage(ValidationError, "no puede superar"):
            cancelar_reserva(
                reserva,
                "Cancelación inválida",
                resolucion_sena="DEVUELTA",
                usuario=self.admin,
                importe_devuelto=Decimal("21.00"),
                medio_devolucion="Transferencia",
                referencia_devolucion="DEVOLUCION-INVALIDA",
                motivo_resolucion="Importe excesivo",
            )

        reserva.refresh_from_db()
        reserva.sena.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(reserva.estado, "PENDIENTE")
        self.assertEqual(reserva.sena.resolucion, "PENDIENTE")
        self.assertEqual(reserva.sena.importe_devuelto, Decimal("0.00"))
        self.assertEqual(self.producto.stock, 5)
        self.assertFalse(MovimientoCaja.objects.exists())
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_conversion_marca_sena_aplicada_y_bloquea_resolucion(self):
        reserva = self.crear(medio="Transferencia")

        factura, _ = convertir_reserva(
            reserva,
            medio_saldo="Transferencia",
            usuario=self.admin,
        )

        reserva.refresh_from_db()
        reserva.sena.refresh_from_db()
        self.assertEqual(reserva.estado, "CONVERTIDA")
        self.assertEqual(reserva.sena.resolucion, "APLICADA")
        self.assertEqual(reserva.sena.resuelto_por, self.admin)
        self.assertIn(str(factura.pk), reserva.sena.motivo_resolucion)
        with self.assertRaisesMessage(ValidationError, "reserva activa"):
            cancelar_reserva(
                reserva,
                "Intento inválido",
                resolucion_sena="DEVUELTA",
            )
        with self.assertRaisesMessage(ValidationError, "reserva convertida"):
            resolver_sena_reserva(
                reserva=reserva,
                resolucion="DEVUELTA",
                usuario=self.admin,
                importe_devuelto=Decimal("20.00"),
                medio_devolucion="Transferencia",
                referencia_devolucion="DEVOLUCION-INVALIDA",
                motivo_resolucion="Intento inválido",
            )

    def test_vencimiento_libera_compromiso_y_deja_sena_pendiente(self):
        reserva = self.crear(medio="Transferencia", cantidad=2)
        self.assertEqual(stock_disponible_producto(self.producto), 3)
        Reserva.objects.filter(pk=reserva.pk).update(
            fecha_limite=timezone.localdate() - timedelta(days=1)
        )
        salida = StringIO()

        call_command("vencer_reservas", stdout=salida)

        reserva.refresh_from_db()
        reserva.sena.refresh_from_db()
        self.producto.refresh_from_db()
        self.assertEqual(reserva.estado, "VENCIDA")
        self.assertEqual(reserva.sena.resolucion, "PENDIENTE")
        self.assertIsNotNone(reserva.sena.fecha_resolucion)
        self.assertContainsText(
            salida.getvalue(),
            "Reservas vencidas: 1. Señas pendientes de resolución: 1.",
        )
        self.assertEqual(self.producto.stock, 5)
        self.assertEqual(stock_disponible_producto(self.producto), 5)
        self.assertFalse(MovimientoProducto.objects.exists())
        self.assertFalse(MovimientoCaja.objects.exists())

        salida = StringIO()
        call_command("vencer_reservas", stdout=salida)
        self.assertContainsText(
            salida.getvalue(),
            "Reservas vencidas: 0. Señas pendientes de resolución: 0.",
        )

    def assertContainsText(self, contenido, texto):
        self.assertIn(texto, contenido)

    def test_resolver_sena_es_post_y_respeta_permisos(self):
        reserva = self.crear(medio="Transferencia")
        cancelar_reserva(
            reserva,
            "Pendiente para permisos",
            resolucion_sena="PENDIENTE",
            motivo_resolucion="Pendiente de autorización",
        )
        url = reverse("noctis:reservas_resolver_sena", args=[reserva.pk])
        datos = {
            "resolucion_sena": "RETENIDA",
            "motivo_resolucion": "Retención autorizada",
        }

        self.assertEqual(self.client.post(url, datos).status_code, 302)
        self.autenticar("Técnico", "tecnico-resolver-sena")
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.logout()
        self.autenticar("Ventas", "ventas-resolver-sena")
        self.assertEqual(self.client.post(url, datos).status_code, 403)
        self.client.logout()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, datos, follow=True)
        reserva.sena.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(reserva.sena.resolucion, "RETENIDA")

        reserva_encargado = self.crear(medio="Transferencia")
        cancelar_reserva(
            reserva_encargado,
            "Pendiente para encargado",
            resolucion_sena="PENDIENTE",
        )
        self.client.logout()
        self.autenticar("Encargado", "encargado-resolver-sena")
        response = self.client.post(
            reverse(
                "noctis:reservas_resolver_sena",
                args=[reserva_encargado.pk],
            ),
            datos,
            follow=True,
        )
        reserva_encargado.sena.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(reserva_encargado.sena.resolucion, "RETENIDA")

    def test_falla_en_egreso_revierte_cancelacion_y_resolucion(self):
        reserva = self.crear(medio="Efectivo")
        self.caja.refresh_from_db()

        with patch(
            "NoctisApp.services.reservas.registrar_movimiento_caja_automatico",
            side_effect=ValidationError("Falla de caja controlada"),
        ):
            with self.assertRaisesMessage(
                ValidationError,
                "Falla de caja controlada",
            ):
                cancelar_reserva(
                    reserva,
                    "Cancelación con falla",
                    resolucion_sena="DEVUELTA",
                    usuario=self.admin,
                    importe_devuelto=Decimal("20.00"),
                    medio_devolucion="Efectivo",
                    motivo_resolucion="Debe revertirse",
                )

        reserva.refresh_from_db()
        reserva.sena.refresh_from_db()
        self.caja.refresh_from_db()
        self.assertEqual(reserva.estado, "PENDIENTE")
        self.assertEqual(reserva.sena.resolucion, "PENDIENTE")
        self.assertEqual(reserva.sena.importe_devuelto, Decimal("0.00"))
        self.assertEqual(self.caja.saldo_actual, Decimal("1020.00"))
        self.assertEqual(MovimientoCaja.objects.count(), 1)
        self.assertFalse(MovimientoProducto.objects.exists())

    def test_detalle_conserva_historial_legible(self):
        reserva = self.crear(medio="Transferencia")
        cancelar_reserva(
            reserva,
            "Cancelación trazable",
            resolucion_sena="DEVUELTA",
            usuario=self.admin,
            importe_devuelto=Decimal("20.00"),
            medio_devolucion="Transferencia",
            referencia_devolucion="DEVOLUCION-TRAZABLE",
            motivo_resolucion="Devolución documentada",
        )
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("noctis:reservas_detail", args=[reserva.pk])
        )

        self.assertContains(response, "ORIGINAL-TRANSFERENCIA")
        self.assertContains(response, "Devuelta")
        self.assertContains(response, "DEVOLUCION-TRAZABLE")
        self.assertContains(response, "Devolución documentada")
        self.assertContains(response, "$20,00", html=False)
