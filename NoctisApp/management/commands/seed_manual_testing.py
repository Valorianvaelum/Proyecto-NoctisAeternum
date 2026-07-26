import os
from collections import defaultdict
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from NoctisApp.models import (
    Caja, Cliente, Dispositivo, Empleado, Insumo, Producto, Proveedor, Servicio,
)


class Command(BaseCommand):
    help = "Crea o actualiza datos determinísticos para pruebas manuales sin borrar datos existentes."

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.totales = defaultdict(int)
        self.por_categoria = defaultdict(lambda: defaultdict(int))
        self.reset_password = False

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-password",
            action="store_true",
            help="Actualiza también la clave de los usuarios demo existentes con NOCTIS_SEED_PASSWORD.",
        )

    def _registrar(self, categoria, estado):
        self.totales[estado] += 1
        self.por_categoria[categoria][estado] += 1

    def _upsert(self, model, categoria, lookup, defaults):
        objeto, creado = model.objects.get_or_create(defaults=defaults, **lookup)
        if creado:
            self._registrar(categoria, "creados")
            return objeto

        modificados = []
        for campo, valor in defaults.items():
            if getattr(objeto, campo) != valor:
                setattr(objeto, campo, valor)
                modificados.append(campo)
        if modificados:
            objeto.save(update_fields=modificados)
            self._registrar(categoria, "actualizados")
        else:
            self._registrar(categoria, "existentes")
        return objeto

    def _usuario(self, username, password, **defaults):
        User = get_user_model()
        usuario = User.objects.filter(username=username).first()
        if usuario is None:
            usuario = User.objects.create_user(username=username, password=password, **defaults)
            self._registrar("usuarios", "creados")
            return usuario

        modificados = []
        for campo, valor in defaults.items():
            if getattr(usuario, campo) != valor:
                setattr(usuario, campo, valor)
                modificados.append(campo)
        if self.reset_password:
            usuario.set_password(password)
            modificados.append("password")
        if modificados:
            usuario.save(update_fields=modificados)
            self._registrar("usuarios", "actualizados")
        else:
            self._registrar("usuarios", "existentes")
        return usuario

    @staticmethod
    def _cuit(base):
        base = str(base)
        if len(base) != 10 or not base.isdigit():
            raise ValueError("La base de CUIT debe contener diez dígitos.")
        factores = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
        verificador = 11 - sum(
            int(digito) * factor for digito, factor in zip(base, factores)
        ) % 11
        if verificador == 11:
            verificador = 0
        elif verificador == 10:
            verificador = 9
        completo = f"{base}{verificador}"
        return f"{completo[:2]}-{completo[2:10]}-{completo[10]}"

    @transaction.atomic
    def handle(self, *args, **options):
        self.reset_password = options["reset_password"]
        password = os.environ.get("NOCTIS_SEED_PASSWORD")
        if not password:
            raise CommandError(
                "Defina NOCTIS_SEED_PASSWORD antes del seed; la clave no se muestra ni se guarda en texto plano."
            )
        try:
            self._crear_datos(password)
        except (IntegrityError, ValidationError, ValueError) as exc:
            self.totales["errores"] += 1
            self.stderr.write(self.style.ERROR(f"Seed revertido: {exc}"))
            raise CommandError("No se pudieron crear los datos; la transacción fue revertida.") from exc
        self._mostrar_resumen()

    def _crear_datos(self, password):
        usuarios = {}
        perfiles = [
            ("demo_admin", "Admin", "Noctis", "demo.admin@example.test", "Administrador", True, True, True, "91000001"),
            ("demo_ventas", "Venta", "Noctis", "demo.ventas@example.test", "Ventas", True, False, False, "91000002"),
            ("demo_tecnico", "Tecnico", "Noctis", "demo.tecnico@example.test", "Técnico", True, False, False, "91000003"),
            ("demo_inactivo", "Inactivo", "Noctis", "demo.inactivo@example.test", "Soporte", False, False, False, "91000004"),
        ]
        for username, nombre, apellido, email, rol, activo, staff, superuser, dni in perfiles:
            usuario = self._usuario(
                username, password, first_name=nombre, last_name=apellido, email=email,
                is_active=activo, is_staff=staff, is_superuser=superuser,
            )
            usuarios[username] = usuario
            self._upsert(
                Empleado, "empleados", {"dni": dni},
                {"nombre": nombre, "apellido": apellido, "email": email,
                 "telefono": f"11910000{int(dni[-2:]):02d}",
                 "direccion": "Dirección de prueba manual", "rol": rol,
                 "activo": activo, "usuario": usuario},
            )

        proveedores = []
        datos_proveedores = [
            ("[DEMO] Hardware Mayorista", "Hardware y componentes"),
            ("[DEMO] Electrónica e Insumos", "Electrónica e insumos técnicos"),
            ("[DEMO] Proveedor General", "Artículos generales"),
        ]
        for indice, (razon, rubro) in enumerate(datos_proveedores, start=1):
            cuit = self._cuit(f"30987654{indice:02d}")
            proveedores.append(self._upsert(
                Proveedor, "proveedores", {"cuit": cuit},
                {"razon_social": razon, "telefono": f"11880000{indice:02d}",
                 "email": f"demo.proveedor{indice}@example.test",
                 "direccion": f"Depósito de prueba: {rubro}", "activo": True},
            ))

        clientes = []
        datos_clientes = [
            ("92000001", "Completo", "Pruebas", None, "Cliente con todos los datos"),
            ("92000002", "Sin", "Cuit", None, "Cliente persona sin CUIT"),
            ("92000003", "Dispositivos", "Pruebas", None, "Cliente para equipos"),
            ("92000004", "Empresa", "Demo", self._cuit("3071234567"), "Cliente empresa con CUIT válido"),
            ("92000005", "Pagos", "Anulaciones", None, "Cliente para cobros y anulaciones"),
        ]
        for indice, (dni, nombre, apellido, cuit, direccion) in enumerate(datos_clientes, start=1):
            clientes.append(self._upsert(
                Cliente, "clientes", {"dni": dni},
                {"nombre": nombre, "apellido": apellido, "cuit": cuit,
                 "telefono": f"11770000{indice:02d}",
                 "email": f"demo.cliente{indice}@example.test",
                 "direccion": direccion, "activo": True},
            ))

        dispositivos = [
            ("[DEMO] Notebook principal", "Notebook", "Lenovo", "T14", "Equipo para orden de trabajo"),
            ("[DEMO] PC escritorio", "PC Escritorio", "Armado", "Noctis-01", "Equipo para presupuesto"),
            ("[DEMO] Monitor", "Monitor", "Samsung", "S24", "Equipo adicional del cliente"),
        ]
        for nombre, tipo, marca, modelo, descripcion in dispositivos:
            self._upsert(
                Dispositivo, "dispositivos",
                {"id_cliente": clientes[2], "nombre_dispositivo": nombre},
                {"tipo": tipo, "marca": marca, "modelo": modelo, "descripcion": descripcion},
            )

        productos = [
            ("[demo] ssd 1 tb", proveedores[0], "85000.00", 25, True, "Stock abundante"),
            ("[demo] memoria ram 16 gb", proveedores[0], "42000.00", 2, True, "Stock bajo"),
            ("[demo] fuente 650 w", proveedores[0], "76000.00", 0, True, "Sin stock"),
            ("[demo] producto inactivo", proveedores[2], "10000.00", 4, False, "No debe ofrecerse"),
            ("[demo] mouse venta directa", proveedores[2], "18000.00", 15, True, "Venta directa"),
            ("[demo] placa de video presupuesto", proveedores[0], "450000.00", 3, True, "Presupuestos"),
        ]
        for nombre, proveedor, precio, stock, activo, descripcion in productos:
            self._upsert(
                Producto, "productos", {"nombre": nombre},
                {"id_proveedor": proveedor, "precio_lista": Decimal(precio),
                 "stock": stock, "activo": activo, "descripcion": descripcion},
            )

        insumos = [
            ("[DEMO] Alcohol isopropílico", "Limpieza", 30, 5, "4500.00"),
            ("[DEMO] Pasta térmica", "Térmicos", 2, 3, "6500.00"),
            ("[DEMO] Tornillos gabinete", "Ferretería", 100, 20, "150.00"),
            ("[DEMO] Cable SATA", "Cableado", 0, 2, "2800.00"),
        ]
        for nombre, categoria, cantidad, minimo, precio in insumos:
            self._upsert(
                Insumo, "insumos", {"nombre": nombre, "categoria": categoria},
                {"descripcion": "Dato de prueba manual", "cantidad": cantidad,
                 "precio_unitario": Decimal(precio),
                 "proveedor": proveedores[1].razon_social,
                 "stock_minimo": minimo, "activo": True},
            )

        servicios = [
            ("[DEMO] Diagnóstico", "15000.00"),
            ("[DEMO] Limpieza y mantenimiento", "28000.00"),
            ("[DEMO] Instalación de sistema operativo", "35000.00"),
            ("[DEMO] Recuperación de datos", "90000.00"),
            ("[DEMO] Reparación electrónica", "75000.00"),
            ("[DEMO] Cambio de componente", "45000.00"),
            ("[DEMO] Armado de PC", "50000.00"),
            ("[DEMO] Configuración de red", "40000.00"),
        ]
        for nombre, precio in servicios:
            self._upsert(
                Servicio, "servicios", {"nombre": nombre},
                {"descripcion": "Servicio preparado para pruebas manuales",
                 "precio_base": Decimal(precio), "activo": True},
            )

        self._upsert(
            Caja, "cajas", {"nombre": "[DEMO] Caja pruebas manuales"},
            {"descripcion": "Caja aislada para cobros, ventas y anulaciones",
             "saldo_inicial": Decimal("0.00"), "saldo_actual": Decimal("0.00"),
             "habilitada": True, "fecha_cierre": None,
             "usuario_responsable": usuarios["demo_admin"]},
        )

    def _mostrar_resumen(self):
        self.stdout.write(self.style.SUCCESS("Seed de pruebas manuales completado."))
        for categoria in sorted(self.por_categoria):
            datos = self.por_categoria[categoria]
            self.stdout.write(
                f"{categoria}: creados={datos['creados']}, actualizados={datos['actualizados']}, existentes={datos['existentes']}"
            )
        self.stdout.write(f"CREADOS: {self.totales['creados']}")
        self.stdout.write(f"ACTUALIZADOS: {self.totales['actualizados']}")
        self.stdout.write(f"EXISTENTES: {self.totales['existentes']}")
        self.stdout.write(f"ERRORES: {self.totales['errores']}")
