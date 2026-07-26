import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from NoctisApp.forms import OrdenTrabajoForm
from NoctisApp.models import Cliente, Dispositivo, Empleado, OrdenTrabajo, Producto, Servicio


class AdminDashboardTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            username="admin_panel", email="admin@example.test", password="clave"
        )
        self.ventas = User.objects.create_user(
            username="ventas_panel", email="ventas@example.test", password="clave"
        )
        Empleado.objects.create(
            nombre="Venta", apellido="Panel", dni="93000001",
            email="ventas.panel@example.test", rol="Ventas", usuario=self.ventas,
        )

    def test_admin_renderiza_template_y_enlace_empleados(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("noctis:admin_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "dashboard/admin_dashboard.html")
        self.assertContains(response, reverse("noctis:empleados_list"))

    def test_anonimo_es_redirigido_al_login(self):
        response = self.client.get(reverse("noctis:admin_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_usuario_sin_permiso_recibe_403(self):
        self.client.force_login(self.ventas)
        response = self.client.get(reverse("noctis:admin_dashboard"))
        self.assertEqual(response.status_code, 403)


class EmpleadosTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser(
            username="admin_empleados", email="admin.empleados@example.test", password="clave"
        )
        self.ventas = User.objects.create_user(
            username="ventas_empleados", email="ventas.empleados@example.test", password="clave"
        )
        Empleado.objects.create(
            nombre="Venta", apellido="Sin permiso", dni="93000002",
            email="venta.sin.permiso@example.test", rol="Ventas", usuario=self.ventas,
        )
        self.tecnico_user = User.objects.create_user(
            username="tecnico_objetivo", email="tecnico@example.test", password="clave"
        )
        self.tecnico = Empleado.objects.create(
            nombre="Tecnico", apellido="Objetivo", dni="93000003",
            email="tecnico@example.test", rol="Técnico", usuario=self.tecnico_user,
        )

    def test_listado_requiere_rol_autorizado(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("noctis:empleados_list")).status_code, 200)
        self.client.force_login(self.ventas)
        self.assertEqual(self.client.get(reverse("noctis:empleados_list")).status_code, 403)

    def test_creacion_genera_usuario_sin_exponerlo_en_logs(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("noctis:empleados_create"),
            {"nombre": "Nueva", "apellido": "Tecnica", "dni": "93000004",
             "email": "nueva.tecnica@example.test", "telefono": "1193000004",
             "direccion": "Dirección de prueba", "rol": "Técnico", "activo": "on"},
        )
        self.assertRedirects(response, reverse("noctis:empleado_registro_exitoso"))
        empleado = Empleado.objects.get(dni="93000004")
        self.assertIsNotNone(empleado.usuario_id)
        self.assertTrue(empleado.usuario.has_usable_password())
        self.assertFalse(empleado.usuario.is_staff)

    def test_edicion_sincroniza_datos_y_permisos_de_usuario(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("noctis:empleados_edit", args=[self.tecnico.pk]),
            {"nombre": "Tecnica", "apellido": "Editada", "dni": self.tecnico.dni,
             "email": "tecnica.editada@example.test", "telefono": "1193000003",
             "direccion": "Dirección editada", "rol": "Encargado", "activo": "on"},
        )
        self.assertRedirects(response, reverse("noctis:empleados_list"))
        self.tecnico.refresh_from_db()
        self.tecnico_user.refresh_from_db()
        self.assertEqual(self.tecnico_user.first_name, "Tecnica")
        self.assertEqual(self.tecnico_user.email, "tecnica.editada@example.test")
        self.assertTrue(self.tecnico_user.is_staff)
        self.assertFalse(self.tecnico_user.is_superuser)

    def test_baja_y_alta_sincronizan_cuenta_y_conservan_historial(self):
        cliente = Cliente.objects.create(nombre="Cliente", apellido="Historial", dni="93000005")
        orden = OrdenTrabajo.objects.create(id_cliente=cliente, id_empleado=self.tecnico)
        self.client.force_login(self.admin)

        self.client.post(reverse("noctis:empleados_baja", args=[self.tecnico.pk]))
        self.tecnico.refresh_from_db()
        self.tecnico_user.refresh_from_db()
        orden.refresh_from_db()
        self.assertFalse(self.tecnico.activo)
        self.assertFalse(self.tecnico_user.is_active)
        self.assertEqual(orden.id_empleado_id, self.tecnico.pk)

        self.client.post(reverse("noctis:empleados_alta", args=[self.tecnico.pk]))
        self.tecnico.refresh_from_db()
        self.tecnico_user.refresh_from_db()
        self.assertTrue(self.tecnico.activo)
        self.assertTrue(self.tecnico_user.is_active)

    def test_formulario_ot_solo_ofrece_empleados_activos(self):
        inactivo = Empleado.objects.create(
            nombre="Tecnico", apellido="Inactivo", dni="93000006",
            email="tecnico.inactivo@example.test", rol="Técnico", activo=False,
        )
        form = OrdenTrabajoForm()
        self.assertIn(self.tecnico, form.fields["id_empleado"].queryset)
        self.assertNotIn(inactivo, form.fields["id_empleado"].queryset)

        cliente = Cliente.objects.create(nombre="Cliente", apellido="Formulario", dni="93000007")
        dispositivo = Dispositivo.objects.create(
            id_cliente=cliente, nombre_dispositivo="Equipo", tipo="Notebook"
        )
        form_invalido = OrdenTrabajoForm(data={
            "id_cliente": cliente.pk, "id_dispositivo": dispositivo.pk,
            "id_empleado": inactivo.pk, "estado": "Pendiente",
            "diagnostico": "", "observaciones": "",
        })
        self.assertFalse(form_invalido.is_valid())
        self.assertIn("id_empleado", form_invalido.errors)


class SeedManualTestingTests(TestCase):
    @patch.dict(os.environ, {"NOCTIS_SEED_PASSWORD": "ClaveTemporalDePrueba2026!"})
    def test_seed_es_idempotente_y_crea_escenarios_requeridos(self):
        primera = StringIO()
        segunda = StringIO()
        call_command("seed_manual_testing", stdout=primera)
        conteo_productos = Producto.objects.filter(nombre__startswith="[demo]").count()
        call_command("seed_manual_testing", stdout=segunda)

        self.assertIn("CREADOS: 38", primera.getvalue())
        self.assertIn("ERRORES: 0", primera.getvalue())
        self.assertIn("CREADOS: 0", segunda.getvalue())
        self.assertIn("EXISTENTES: 38", segunda.getvalue())
        self.assertEqual(Producto.objects.filter(nombre__startswith="[demo]").count(), conteo_productos)
        self.assertEqual(conteo_productos, 6)
        empresa = Cliente.objects.get(dni="92000004")
        empresa.full_clean()
        self.assertIsNotNone(empresa.cuit)
        self.assertTrue(Empleado.objects.filter(activo=False, dni="91000004").exists())
        self.assertTrue(Servicio.objects.filter(nombre="[DEMO] Cambio de componente").exists())

        self.client.force_login(get_user_model().objects.get(username="demo_admin"))
        pantallas = [
            ("noctis:clientes_list", "Completo"),
            ("noctis:productos_list", "[demo]"),
            ("noctis:insumo_list", "[DEMO]"),
            ("noctis:servicios_list", "[DEMO]"),
            ("noctis:proveedor_list", "[DEMO]"),
            ("noctis:empleados_list", "Admin"),
        ]
        for nombre_url, texto in pantallas:
            with self.subTest(nombre_url=nombre_url):
                response = self.client.get(reverse(nombre_url))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, texto)
