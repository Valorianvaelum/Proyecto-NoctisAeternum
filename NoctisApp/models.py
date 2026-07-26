# ===========================================
# models2.py — Versión depurada (Bloques 1–9)
# ===========================================

# ==========================
# IMPORTS
# ==========================
from decimal import Decimal, ROUND_HALF_UP

from django.db import models, transaction
from django.core.validators import MinValueValidator, RegexValidator
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.contrib.auth import get_user_model

User = get_user_model()


def validar_cuit(value):
    """Valida el dígito verificador de un CUIT argentino."""
    if not value:
        return
    digitos = "".join(filter(str.isdigit, value))
    if len(digitos) != 11:
        raise ValidationError("El CUIT debe contener 11 dígitos.")
    factores = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    resto = sum(int(digito) * factor for digito, factor in zip(digitos[:10], factores)) % 11
    verificador = 11 - resto
    if verificador == 11:
        verificador = 0
    elif verificador == 10:
        verificador = 9
    if verificador != int(digitos[-1]):
        raise ValidationError("El CUIT ingresado no es válido.")


# ===========================================
# BLOQUE 1 — PRODUCTOS Y FACTURACIÓN
# ===========================================
# ==========================
# PRODUCTOS
# ==========================
# ===========================================
# models.py — Modelo: Producto (versión estable)
# ===========================================
from django.db import models
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from decimal import Decimal

class Producto(models.Model):
    id_producto = models.AutoField(primary_key=True)
    id_proveedor = models.ForeignKey(
        "Proveedor",
        on_delete=models.RESTRICT,
        db_column="id_proveedor",
        related_name="productos",
        verbose_name="Proveedor",
    )
    nombre = models.CharField(
        max_length=150,
        unique=True,
        help_text="Nombre identificatorio del producto."
    )
    descripcion = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        help_text="Detalles adicionales del producto."
    )
    precio_lista = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Precio base del producto (sin impuestos).",
    )
    stock = models.PositiveIntegerField(
        default=0,
        help_text="Cantidad disponible en inventario."
    )
    activo = models.BooleanField(default=True)

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "producto"
        ordering = ["nombre"]
        indexes = [
            models.Index(fields=["nombre"]),
            models.Index(fields=["id_proveedor"]),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(stock__gte=0), name="producto_stock_no_negativo"
            ),
        ]

    def __str__(self):
        estado = "Activo" if self.activo else "Inactivo"
        return f"{self.nombre} ({estado})"

    # ==========================
    # VALIDACIONES Y NORMALIZACIÓN
    # ==========================
    def clean(self):
        """Normaliza y valida campos antes de guardar."""
        if self.nombre:
            self.nombre = self.nombre.strip().capitalize()

        if self.precio_lista is not None and self.precio_lista <= 0:
            raise ValidationError({"precio_lista": "El precio debe ser mayor que 0."})

        if self.stock is not None and self.stock < 0:
            raise ValidationError({"stock": "El stock no puede ser negativo."})

    def save(self, *args, **kwargs):
        """Guarda con validación previa."""
        self.full_clean()
        super().save(*args, **kwargs)

    # ==========================
    # MÉTODOS ÚTILES
    # ==========================
    def ajustar_stock(self, cantidad: int):
        """Aumenta o reduce el stock del producto de forma segura."""
        nuevo_stock = self.stock + cantidad
        if nuevo_stock < 0:
            raise ValidationError("No hay suficiente stock disponible.")
        self.stock = nuevo_stock
        self.save(update_fields=["stock", "ultima_modificacion"])


class MovimientoProducto(models.Model):
    TIPOS = [
        ("entrada", "Entrada"),
        ("salida", "Salida"),
        ("ajuste", "Ajuste"),
        ("venta", "Venta"),
    ]

    producto = models.ForeignKey(
        "Producto", models.PROTECT, related_name="movimientos_stock"
    )
    tipo = models.CharField(max_length=10, choices=TIPOS)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    stock_anterior = models.PositiveIntegerField()
    stock_posterior = models.PositiveIntegerField()
    motivo = models.CharField(max_length=255)
    factura = models.ForeignKey(
        "Factura", models.SET_NULL, null=True, blank=True, related_name="movimientos_productos"
    )
    creado_por = models.ForeignKey(
        "auth.User", models.SET_NULL, null=True, blank=True, related_name="movimientos_productos"
    )
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "movimiento_producto"
        ordering = ["-fecha"]
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="mov_producto_cantidad_positiva"
            )
        ]

    def __str__(self):
        return f"{self.producto.nombre}: {self.stock_anterior} → {self.stock_posterior}"

    def valor_total_en_stock(self) -> Decimal:
        """Devuelve el valor total de este producto en inventario."""
        return (self.precio_lista * Decimal(self.stock)).quantize(Decimal("0.01"))


# ==========================
# FACTURA PRODUCTO
# ==========================
class FacturaProducto(models.Model):
    id_fact_prod = models.AutoField(primary_key=True)
    id_factura = models.ForeignKey(
        "Factura", models.RESTRICT, db_column="id_factura", related_name="items_producto"
    )
    id_producto = models.ForeignKey(
        "Producto", models.RESTRICT, db_column="id_producto", related_name="facturas"
    )
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "factura_producto"
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="factura_prod_cant_positiva"
            ),
        ]

    def __str__(self):
        return f"Producto: {self.id_producto.nombre} x{self.cantidad}"

    def clean(self):
        if self.cantidad <= 0:
            raise ValidationError({"cantidad": "La cantidad debe ser mayor a 0."})
        if self.precio_unitario <= 0:
            raise ValidationError({"precio_unitario": "El precio debe ser mayor a 0."})

    def save(self, *args, **kwargs):
        self.full_clean()
        self.subtotal = (self.cantidad * self.precio_unitario).quantize(
            Decimal("0.01")
        )
        super().save(*args, **kwargs)


# ==========================
# FACTURA SERVICIO
# ==========================
class FacturaServicio(models.Model):
    id_factura_serv = models.AutoField(primary_key=True)
    id_factura = models.ForeignKey(
        "Factura", models.CASCADE, related_name="items_servicio"
    )
    id_servicio = models.ForeignKey(
        "Servicio", models.SET_NULL, null=True, blank=True
    )
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "factura_servicio"
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="factura_serv_cant_positiva"
            ),
        ]

    def __str__(self):
        return f"Servicio: {self.descripcion or 'Sin descripción'} (${self.subtotal})"

    def clean(self):
        if self.precio_unitario <= 0:
            raise ValidationError({"precio_unitario": "El precio debe ser mayor a 0."})

    def save(self, *args, **kwargs):
        self.full_clean()
        self.subtotal = (Decimal(self.cantidad) * self.precio_unitario).quantize(
            Decimal("0.01")
        )
        super().save(*args, **kwargs)


# ===========================================
# BLOQUE 2 — PRESUPUESTOS (productos + servicios)
# ===========================================
# ==========================
# PRESUPUESTO
# ==========================
class Presupuesto(models.Model):
    id_presupuesto = models.AutoField(primary_key=True)
    id_cliente = models.ForeignKey(
        "Cliente",
        models.RESTRICT,
        db_column="id_cliente",
        related_name="presupuestos",
    )
    id_dispositivo = models.ForeignKey(
        "Dispositivo",
        models.SET_NULL,
        db_column="id_dispositivo",
        blank=True,
        null=True,
        related_name="presupuestos",
    )
    fecha = models.DateTimeField(default=timezone.now)
    validez_hasta = models.DateField(blank=True, null=True)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    descuento = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estado = models.CharField(
        max_length=30,
        choices=[
            ("Pendiente", "Pendiente"),
            ("Aprobado", "Aprobado"),
            ("Rechazado", "Rechazado"),
            ("Vencido", "Vencido"),
        ],
        default="Pendiente",
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "presupuesto"
        ordering = ["-fecha"]
        indexes = [
            models.Index(fields=["id_cliente"]),
            models.Index(fields=["estado"]),
        ]

    def __str__(self):
        return f"Presupuesto #{self.id_presupuesto} ({self.estado})"

    # 🔒 Validaciones lógicas
    def clean(self):
        if self.subtotal < 0:
            raise ValidationError({"subtotal": "El subtotal no puede ser negativo."})
        if self.descuento < 0:
            raise ValidationError({"descuento": "El descuento no puede ser negativo."})
        if self.total < 0:
            raise ValidationError({"total": "El total no puede ser negativo."})
        if self.subtotal < self.descuento:
            raise ValidationError(
                {"descuento": "El descuento no puede ser mayor al subtotal."}
            )
        esperado = (self.subtotal - self.descuento).quantize(Decimal("0.01"))
        if esperado != self.total:
            raise ValidationError(
                {
                    "total": f"El total ({self.total}) no coincide con subtotal - descuento ({esperado})."
                }
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    # 🧮 Métodos de negocio
    def calcular_totales(self):
        """Recalcula subtotal, descuento y total según los ítems asociados."""
        subtotal = Decimal("0.00")

        for item in self.productos.all():
            subtotal += item.subtotal or Decimal("0.00")
        for item in self.servicios.all():
            subtotal += item.subtotal or Decimal("0.00")

        self.subtotal = subtotal
        self.total = (subtotal - self.descuento).quantize(Decimal("0.01"))
        self.save(update_fields=["subtotal", "total", "ultima_modificacion"])

    def vencido(self) -> bool:
        """Devuelve True si la fecha actual supera la validez."""
        return bool(self.validez_hasta and self.validez_hasta < timezone.now().date())


# ==========================
# PRESUPUESTO PRODUCTO
# ==========================
class PresupuestoProducto(models.Model):
    id_presu_prod = models.AutoField(primary_key=True)
    id_presupuesto = models.ForeignKey(
        "Presupuesto", models.CASCADE, related_name="productos"
    )
    id_producto = models.ForeignKey(
        "Producto", models.CASCADE, related_name="presupuestos"
    )
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "presupuesto_producto"
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="presu_prod_cant_positiva"
            ),
        ]

    def __str__(self):
        return f"{self.id_producto.nombre} x{self.cantidad}"

    def clean(self):
        if self.precio_unitario <= 0:
            raise ValidationError({"precio_unitario": "El precio debe ser mayor a 0."})

    def save(self, *args, **kwargs):
        self.full_clean()
        self.subtotal = (Decimal(self.cantidad) * self.precio_unitario).quantize(
            Decimal("0.01")
        )
        super().save(*args, **kwargs)
        self.id_presupuesto.calcular_totales()


# ==========================
# PRESUPUESTO SERVICIO
# ==========================
class PresupuestoServicio(models.Model):
    id_presu_serv = models.AutoField(primary_key=True)
    id_presupuesto = models.ForeignKey(
        "Presupuesto", models.CASCADE, related_name="servicios"
    )
    id_servicio = models.ForeignKey(
        "Servicio", models.CASCADE, related_name="presupuestos"
    )
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "presupuesto_servicio"
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="presu_serv_cant_positiva"
            ),
        ]

    def __str__(self):
        return f"Servicio: {self.descripcion or self.id_servicio.nombre} (${self.subtotal})"

    def clean(self):
        if self.precio_unitario <= 0:
            raise ValidationError({"precio_unitario": "El precio debe ser mayor a 0."})

    def save(self, *args, **kwargs):
        self.full_clean()
        self.subtotal = (Decimal(self.cantidad) * self.precio_unitario).quantize(
            Decimal("0.01")
        )
        super().save(*args, **kwargs)
        self.id_presupuesto.calcular_totales()


# ===========================================
# BLOQUE 3 — ÓRDENES DE TRABAJO (OT)
# ===========================================
# ==========================
# ORDEN DE TRABAJO
# ==========================
class OrdenTrabajo(models.Model):
    ESTADOS = [
        ("Pendiente", "Pendiente"),
        ("En proceso", "En proceso"),
        ("Finalizada", "Finalizada"),
        ("Entregada", "Entregada"),
        ("Cancelada", "Cancelada"),
    ]

    id_ot = models.AutoField(primary_key=True)
    id_cliente = models.ForeignKey(
        "Cliente",
        models.RESTRICT,
        db_column="id_cliente",
        related_name="ordenes_trabajo",
    )
    id_dispositivo = models.ForeignKey(
        "Dispositivo",
        models.SET_NULL,
        db_column="id_dispositivo",
        blank=True,
        null=True,
        related_name="ordenes_trabajo",
    )
    id_empleado = models.ForeignKey(
        "Empleado",
        models.SET_NULL,
        db_column="id_empleado",
        blank=True,
        null=True,
        related_name="ordenes_trabajo",
    )
    solicitud_origen = models.OneToOneField(
        "SolicitudServicio",
        models.SET_NULL,
        null=True,
        blank=True,
        related_name="orden_trabajo_generada",
    )
    fecha_ingreso = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateField(blank=True, null=True)
    diagnostico = models.CharField(max_length=500, blank=True, null=True)
    observaciones = models.TextField(blank=True, null=True)
    estado = models.CharField(max_length=30, choices=ESTADOS, default="Pendiente")
    costo_estimado = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "orden_trabajo"
        ordering = ["-fecha_ingreso"]
        indexes = [
            models.Index(fields=["estado"]),
            models.Index(fields=["id_cliente"]),
        ]

    def __str__(self):
        return f"OT #{self.id_ot} — {self.estado}"

    # 🔒 Validaciones
    def clean(self):
        if self.costo_estimado < 0:
            raise ValidationError(
                {"costo_estimado": "El costo estimado no puede ser negativo."}
            )
        if self.total < 0:
            raise ValidationError({"total": "El total no puede ser negativo."})
        if self.estado in ("Finalizada", "Entregada") and not self.fecha_cierre:
            self.fecha_cierre = timezone.localdate()

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    # 🧮 Métodos de cálculo
    def calcular_totales(self):
        """Recalcula totales en base a los ítems de productos y servicios."""
        total = Decimal("0.00")

        for p in self.productos.all():
            total += p.subtotal or Decimal("0.00")
        for s in self.servicios.all():
            total += s.subtotal or Decimal("0.00")

        self.total = total.quantize(Decimal("0.01"))
        self.save(update_fields=["total", "ultima_modificacion"])

    def finalizar(self):
        """Marca la orden como finalizada y registra la fecha de cierre."""
        self.estado = "Finalizada"
        self.fecha_cierre = timezone.now().date()
        self.save(update_fields=["estado", "fecha_cierre"])


# ==========================
# OT PRODUCTO
# ==========================
class OtProducto(models.Model):
    id_ot_prod = models.AutoField(primary_key=True)
    id_ot = models.ForeignKey("OrdenTrabajo", models.CASCADE, related_name="productos")
    id_producto = models.ForeignKey(
        "Producto", models.CASCADE, related_name="ordenes_trabajo"
    )
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ot_producto"
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="ot_prod_cant_positiva"
            ),
        ]

    def __str__(self):
        return f"{self.id_producto.nombre} x{self.cantidad}"

    def clean(self):
        if self.precio_unitario <= 0:
            raise ValidationError({"precio_unitario": "El precio debe ser mayor a 0."})

    @transaction.atomic
    def save(self, *args, **kwargs):
        self.full_clean()
        self.subtotal = (Decimal(self.cantidad) * self.precio_unitario).quantize(
            Decimal("0.01")
        )
        super().save(*args, **kwargs)

        # Actualiza el total de la OT
        self.id_ot.calcular_totales()

        # Descuenta el stock automáticamente
        self.id_producto.ajustar_stock(-self.cantidad)


# ==========================
# OT SERVICIO
# ==========================
class OtServicio(models.Model):
    id_ot_serv = models.AutoField(primary_key=True)
    id_ot = models.ForeignKey("OrdenTrabajo", models.CASCADE, related_name="servicios")
    id_servicio = models.ForeignKey(
        "Servicio", models.CASCADE, related_name="ordenes_trabajo"
    )
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)
    subtotal = models.DecimalField(
        max_digits=12, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ot_servicio"
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="ot_serv_cant_positiva"
            ),
        ]

    def __str__(self):
        return f"Servicio: {self.id_servicio.nombre} (${self.subtotal})"

    def clean(self):
        if self.precio_unitario <= 0:
            raise ValidationError({"precio_unitario": "El precio debe ser mayor a 0."})

    def save(self, *args, **kwargs):
        self.full_clean()
        self.subtotal = (Decimal(self.cantidad) * self.precio_unitario).quantize(
            Decimal("0.01")
        )
        super().save(*args, **kwargs)
        self.id_ot.calcular_totales()


# ===========================================
# BLOQUE 4 — CAJA y MOVIMIENTOS
# ===========================================
# ==========================
# CAJA
# ==========================
class Caja(models.Model):
    id_caja = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    fecha_apertura = models.DateTimeField(default=timezone.now)
    fecha_cierre = models.DateTimeField(blank=True, null=True)
    saldo_inicial = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    saldo_actual = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    habilitada = models.BooleanField(default=True)
    usuario_responsable = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="cajas",
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "caja"
        ordering = ["-fecha_apertura"]
        verbose_name_plural = "Cajas"

    def __str__(self):
        estado = "Abierta" if self.habilitada else "Cerrada"
        return f"{self.nombre} ({estado} — Saldo: ${self.saldo_actual:.2f})"

    # ============================================================
    # 🔒 VALIDACIONES
    # ============================================================
    def clean(self):
        if self.saldo_inicial < 0:
            raise ValidationError({"saldo_inicial": "El saldo inicial no puede ser negativo."})
        if self.saldo_actual < 0:
            raise ValidationError({"saldo_actual": "El saldo actual no puede ser negativo."})

    # ============================================================
    # 🧮 MÉTODOS DE CÁLCULO
    # ============================================================
    def total_ingresos(self):
        return (
            self.movimientos.filter(tipo="ingreso").aggregate(models.Sum("monto"))["monto__sum"]
            or Decimal("0.00")
        )

    def total_egresos(self):
        return (
            self.movimientos.filter(tipo="egreso").aggregate(models.Sum("monto"))["monto__sum"]
            or Decimal("0.00")
        )

    def saldo_final(self):
        return (
            self.saldo_inicial + self.total_ingresos() - self.total_egresos()
        ).quantize(Decimal("0.01"))

    # ==========================================================
    # 🧮 MÉTODOS DE OPERACIÓN
    # ==========================================================

    def cerrar(self):
        """Cierra la caja sin fabricar movimientos de ajuste artificiales."""
        if not self.habilitada:
            return self.saldo_actual
        self.habilitada = False
        self.fecha_cierre = timezone.now()
        self.save(update_fields=["habilitada", "fecha_cierre", "ultima_modificacion"])
        return self.saldo_actual


    def cerrar_caja(self):
        """Alias compatible con versiones anteriores o vistas que llamen a caja.cerrar_caja()."""
        self.cerrar()
        return self.saldo_actual

    def reabrir(self):
        """Permite volver a operar con la caja."""
        self.habilitada = True
        self.fecha_cierre = None
        self.save(update_fields=["habilitada", "fecha_cierre"])

    def reabrir_caja(self):
        """Alias para compatibilidad con vistas que llamen a reabrir_caja()."""
        self.reabrir()



# ==========================
# MOVIMIENTO DE CAJA
# ==========================
class MovimientoCaja(models.Model):
    TIPOS = [
        ("ingreso", "Ingreso"),
        ("egreso", "Egreso"),
        ("ajuste", "Ajuste"),
    ]

    id_movimiento = models.AutoField(primary_key=True)
    caja = models.ForeignKey(             # ✅ coherente con tu modelo Caja
        "Caja",
        on_delete=models.PROTECT,
        related_name="movimientos"
    )
    empleado = models.ForeignKey(         # ✅ coherente con tu modelo Empleado
        "Empleado",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_caja"
    )
    pago = models.OneToOneField(
        "Pago",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movimiento_caja",
    )
    sena_reserva = models.OneToOneField(
        "SenaReserva",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movimiento_caja",
    )
    devolucion_sena_reserva = models.OneToOneField(
        "SenaReserva",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movimiento_devolucion",
    )
    reverso_de = models.OneToOneField(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movimiento_reverso",
    )
    tipo = models.CharField(max_length=10, choices=TIPOS)
    monto = models.DecimalField(
    max_digits=10,
    decimal_places=2,
    validators=[MinValueValidator(Decimal("0.00"))],
)
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    saldo_resultante = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    fecha = models.DateTimeField(default=timezone.now)

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "movimiento_caja"
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["tipo", "fecha"])]
        constraints = [
            models.CheckConstraint(
                check=models.Q(monto__gt=0), name="movimiento_caja_monto_positivo"
            ),
        ]

    def __str__(self):
        signo = "+" if self.tipo == "ingreso" else "-"
        return f"{signo}${self.monto} — {self.descripcion or 'Movimiento'}"

    def save(self, *args, **kwargs):
        """Persiste el asiento; el saldo se actualiza en el servicio financiero."""
        self.full_clean()
        super().save(*args, **kwargs)



# ===========================================
# BLOQUE 5 — FACTURAS Y PAGOS
# ===========================================
# ==========================
# FACTURA
# ==========================
class Factura(models.Model):
    TIPOS = [
        ("directa", "Venta directa"),
        ("servicio", "Servicio / OT"),
        ("presupuesto", "Presupuesto aprobado"),
    ]

    ESTADOS = [
        ("emitida", "Emitida"),
        ("pagada", "Pagada"),
        ("anulada", "Anulada"),
        ("pendiente", "Pendiente"),
    ]

    id_factura = models.AutoField(primary_key=True)
    id_cliente = models.ForeignKey(
        "Cliente",
        models.RESTRICT,
        db_column="id_cliente",
        related_name="facturas",
    )
    id_ot = models.ForeignKey(
        "OrdenTrabajo",
        models.SET_NULL,
        db_column="id_ot",
        blank=True,
        null=True,
        related_name="facturas",
    )
    id_solicitud = models.ForeignKey(
        "SolicitudServicio",
        models.SET_NULL,
        db_column="id_solicitud",
        blank=True,
        null=True,
        related_name="facturas",
    )
    id_presupuesto = models.OneToOneField(
        "Presupuesto",
        models.SET_NULL,
        null=True,
        blank=True,
        related_name="factura_generada",
    )
    cliente_nombre_snapshot = models.CharField(max_length=100, blank=True, null=True)
    cliente_apellido_snapshot = models.CharField(max_length=100, blank=True, null=True)
    cliente_dni_snapshot = models.CharField(max_length=8, blank=True, null=True)
    cliente_cuit_snapshot = models.CharField(max_length=20, blank=True, null=True)
    cliente_email_snapshot = models.EmailField(max_length=150, blank=True, null=True)
    cliente_telefono_snapshot = models.CharField(max_length=50, blank=True, null=True)

    fecha = models.DateTimeField(auto_now_add=True)
    punto_venta = models.IntegerField()
    nro_comprobante = models.BigIntegerField()
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    descuento = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    impuestos = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    estado = models.CharField(max_length=30, choices=ESTADOS, default="emitida")
    tipo = models.CharField(max_length=20, choices=TIPOS, default="directa")

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "factura"
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["estado", "tipo", "fecha"])]
        constraints = [
            models.UniqueConstraint(
                fields=["punto_venta", "nro_comprobante"],
                name="factura_comprobante_por_punto_venta_unico",
            ),
        ]

    def __str__(self):
        return f"F {self.punto_venta:04d}-{self.nro_comprobante} ({self.tipo})"

    @property
    def tiene_snapshot_cliente(self):
        return self.cliente_nombre_snapshot is not None

    @property
    def cliente_nombre_comprobante(self):
        return self.cliente_nombre_snapshot if self.tiene_snapshot_cliente else self.id_cliente.nombre

    @property
    def cliente_apellido_comprobante(self):
        return self.cliente_apellido_snapshot if self.tiene_snapshot_cliente else self.id_cliente.apellido

    @property
    def cliente_dni_comprobante(self):
        return self.cliente_dni_snapshot if self.tiene_snapshot_cliente else self.id_cliente.dni

    @property
    def cliente_cuit_comprobante(self):
        return self.cliente_cuit_snapshot if self.tiene_snapshot_cliente else self.id_cliente.cuit

    @property
    def cliente_email_comprobante(self):
        return self.cliente_email_snapshot if self.tiene_snapshot_cliente else self.id_cliente.email

    @property
    def cliente_telefono_comprobante(self):
        return self.cliente_telefono_snapshot if self.tiene_snapshot_cliente else self.id_cliente.telefono

    # 🔒 Validaciones
    def clean(self):
        errores = {}

        if not self.id_cliente:
            errores["id_cliente"] = "Debe asignar un cliente."
        if self.subtotal < 0:
            errores["subtotal"] = "El subtotal no puede ser negativo."
        if self.impuestos < 0:
            errores["impuestos"] = "Los impuestos no pueden ser negativos."
        if self.descuento < 0:
            errores["descuento"] = "El descuento no puede ser negativo."
        if self.descuento > self.subtotal:
            errores["descuento"] = "El descuento no puede superar el subtotal."
        if self.total < 0:
            errores["total"] = "El total no puede ser negativo."

        esperado = (self.subtotal - self.descuento + self.impuestos).quantize(
            Decimal("0.01")
        )
        if esperado != self.total:
            errores["total"] = (
                f"El total ({self.total}) no coincide con subtotal - descuento + impuestos ({esperado})."
            )

        if self.tipo == "servicio" and not (self.id_ot or self.id_solicitud):
            errores["tipo"] = "Las facturas de servicio deben vincularse a una OT o Solicitud."

        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    # 🧮 Métodos de cálculo
    def calcular_totales(self):
        subtotal = Decimal("0.00")

        for p in self.items_producto.all():
            subtotal += p.subtotal or Decimal("0.00")
        for s in self.items_servicio.all():
            subtotal += s.subtotal or Decimal("0.00")

        self.subtotal = subtotal
        self.total = (subtotal - self.descuento + self.impuestos).quantize(Decimal("0.01"))
        self.save(update_fields=["subtotal", "total", "ultima_modificacion"])

    # ⚙️ Estados
    def marcar_pagada(self):
        self.estado = "pagada"
        self.save(update_fields=["estado"])

    @property
    def total_pagado(self):
        return (
            self.pagos.aggregate(total=models.Sum("monto"))["total"]
            or Decimal("0.00")
        )

    @property
    def saldo_pendiente(self):
        return max(self.total - self.total_pagado, Decimal("0.00"))

    def anular(self):
        """Anula la factura mediante el servicio transaccional e idempotente."""
        from NoctisApp.services.finanzas import anular_factura

        return anular_factura(self)


# ==========================
# PAGO
# ==========================
class Pago(models.Model):
    MEDIOS = [
        ("Efectivo", "Efectivo"),
        ("Transferencia", "Transferencia"),
        ("Tarjeta", "Tarjeta"),
        ("Otro", "Otro"),
    ]
    TIPOS_TARJETA = [
        ("Debito", "Débito"),
        ("Credito", "Crédito"),
    ]
    BANCOS_TARJETA = [
        ("Banco Nacion", "Banco Nación"),
        ("Banco Macro", "Banco Macro"),
        ("Banco Galicia", "Banco Galicia"),
        ("Mercado Pago", "Mercado Pago"),
        ("Naranja X", "Naranja X"),
        ("Otro", "Otro"),
    ]
    MARCAS_TARJETA = [
        ("Visa", "Visa"),
        ("Mastercard", "Mastercard"),
        ("Cabal", "Cabal"),
        ("American Express", "American Express"),
        ("Naranja", "Naranja"),
        ("Otra", "Otra"),
    ]

    id_pago = models.AutoField(primary_key=True)
    id_factura = models.ForeignKey(
        "Factura", models.RESTRICT, db_column="id_factura", related_name="pagos"
    )
    fecha = models.DateTimeField(default=timezone.now)
    monto = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    medio = models.CharField(max_length=30, choices=MEDIOS, default="Efectivo")
    referencia = models.CharField(max_length=150, blank=True, null=True)
    tipo_tarjeta = models.CharField(
        max_length=10, choices=TIPOS_TARJETA, blank=True, null=True
    )
    banco_emisor = models.CharField(
        max_length=50, choices=BANCOS_TARJETA, blank=True, null=True
    )
    marca_tarjeta = models.CharField(
        max_length=30, choices=MARCAS_TARJETA, blank=True, null=True
    )
    cuotas = models.PositiveSmallIntegerField(blank=True, null=True)
    porcentaje_recargo = models.DecimalField(
        max_digits=5, decimal_places=2, blank=True, null=True
    )
    importe_base = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )
    importe_recargo = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )
    total_cobrado = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "pago"
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["medio", "fecha"])]

    def __str__(self):
        return f"Pago #{self.id_pago} — {self.medio} ${self.monto}"

    @property
    def importe_por_cuota(self):
        if not self.cuotas or self.total_cobrado is None:
            return None
        return (self.total_cobrado / Decimal(self.cuotas)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def tiene_datos_tarjeta(self):
        return bool(self.tipo_tarjeta)

    def save(self, *args, **kwargs):
        """Persiste el pago; sus efectos se coordinan desde el servicio financiero."""
        self.full_clean()
        super().save(*args, **kwargs)


# ==========================
# RESERVAS Y SEÑAS
# ==========================
class Reserva(models.Model):
    ORIGENES = [
        ("PRODUCTO_FISICO", "Producto físico"),
        ("TIENDA_ONLINE", "Tienda online"),
        ("PREVENTA", "Preventa"),
    ]
    ESTADOS = [
        ("PENDIENTE", "Pendiente"),
        ("CONFIRMADA", "Confirmada"),
        ("CANCELADA", "Cancelada"),
        ("VENCIDA", "Vencida"),
        ("CONVERTIDA", "Convertida"),
    ]
    ESTADOS_ACTIVOS = ("PENDIENTE", "CONFIRMADA")

    id_reserva = models.AutoField(primary_key=True)
    cliente = models.ForeignKey(
        "Cliente", models.RESTRICT, related_name="reservas"
    )
    cliente_nombre_snapshot = models.CharField(max_length=100)
    cliente_apellido_snapshot = models.CharField(max_length=100)
    cliente_dni_snapshot = models.CharField(max_length=8)
    cliente_cuit_snapshot = models.CharField(max_length=20, blank=True, null=True)
    cliente_email_snapshot = models.EmailField(max_length=150, blank=True, null=True)
    cliente_telefono_snapshot = models.CharField(max_length=50, blank=True, null=True)
    producto = models.ForeignKey(
        "Producto",
        models.PROTECT,
        related_name="reservas",
        blank=True,
        null=True,
    )
    producto_nombre_snapshot = models.CharField(max_length=255)
    origen = models.CharField(max_length=20, choices=ORIGENES)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    precio_referencia = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_limite = models.DateField()
    estado = models.CharField(max_length=15, choices=ESTADOS, default="PENDIENTE")
    observaciones = models.TextField(blank=True, null=True)
    empleado_creador = models.ForeignKey(
        "Empleado",
        models.SET_NULL,
        related_name="reservas_creadas",
        blank=True,
        null=True,
    )
    factura_resultante = models.OneToOneField(
        "Factura",
        models.SET_NULL,
        related_name="reserva_origen",
        blank=True,
        null=True,
    )
    fecha_conversion = models.DateTimeField(blank=True, null=True)
    fecha_cancelacion = models.DateTimeField(blank=True, null=True)
    motivo_cancelacion = models.CharField(max_length=255, blank=True, null=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reserva"
        ordering = ["-fecha_creacion"]
        indexes = [
            models.Index(fields=["estado", "origen", "fecha_limite"]),
            models.Index(fields=["cliente", "estado"]),
            models.Index(fields=["producto", "estado"]),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gt=0), name="reserva_cantidad_positiva"
            ),
            models.CheckConstraint(
                check=models.Q(precio_referencia__gt=0),
                name="reserva_precio_positivo",
            ),
        ]

    def __str__(self):
        return f"Reserva #{self.pk} - {self.producto_nombre_snapshot}"

    @property
    def subtotal_estimado(self):
        return (self.precio_referencia * self.cantidad).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def impuestos_estimados(self):
        return (self.subtotal_estimado * Decimal("0.21")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def total_estimado(self):
        return self.subtotal_estimado + self.impuestos_estimados

    @property
    def activa(self):
        return self.estado in self.ESTADOS_ACTIVOS

    @property
    def resolucion_sena(self):
        try:
            return self.sena.resolucion
        except SenaReserva.DoesNotExist:
            return "SIN_SENA"

    def clean(self):
        if self.origen == "PRODUCTO_FISICO" and not self.producto_id:
            raise ValidationError(
                {"producto": "Una reserva de producto físico requiere un producto."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


class SenaReserva(models.Model):
    RESOLUCIONES = [
        ("SIN_SENA", "Sin seña"),
        ("PENDIENTE", "Pendiente"),
        ("DEVUELTA", "Devuelta"),
        ("RETENIDA", "Retenida"),
        ("APLICADA", "Aplicada a factura"),
    ]
    MEDIOS_DEVOLUCION = Pago.MEDIOS[:3]

    id_sena = models.AutoField(primary_key=True)
    reserva = models.OneToOneField(
        Reserva, models.PROTECT, related_name="sena"
    )
    fecha = models.DateTimeField(default=timezone.now)
    monto = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    medio = models.CharField(max_length=30, choices=Pago.MEDIOS)
    referencia = models.CharField(max_length=150, blank=True, null=True)
    tipo_tarjeta = models.CharField(
        max_length=10, choices=Pago.TIPOS_TARJETA, blank=True, null=True
    )
    banco_emisor = models.CharField(
        max_length=50, choices=Pago.BANCOS_TARJETA, blank=True, null=True
    )
    marca_tarjeta = models.CharField(
        max_length=30, choices=Pago.MARCAS_TARJETA, blank=True, null=True
    )
    cuotas = models.PositiveSmallIntegerField(blank=True, null=True)
    porcentaje_recargo = models.DecimalField(
        max_digits=5, decimal_places=2, blank=True, null=True
    )
    importe_base = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )
    importe_recargo = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )
    total_cobrado = models.DecimalField(
        max_digits=10, decimal_places=2, blank=True, null=True
    )
    resolucion = models.CharField(
        max_length=15,
        choices=RESOLUCIONES,
        default="PENDIENTE",
    )
    importe_devuelto = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    fecha_resolucion = models.DateTimeField(blank=True, null=True)
    resuelto_por = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
        related_name="senas_resueltas",
    )
    motivo_resolucion = models.TextField(blank=True, null=True)
    medio_devolucion = models.CharField(
        max_length=30,
        choices=MEDIOS_DEVOLUCION,
        blank=True,
        null=True,
    )
    referencia_devolucion = models.CharField(
        max_length=150,
        blank=True,
        null=True,
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sena_reserva"
        ordering = ["-fecha"]
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(importe_devuelto__gte=0)
                    & models.Q(importe_devuelto__lte=models.F("monto"))
                ),
                name="sena_importe_devuelto_valido",
            )
        ]

    def __str__(self):
        return f"Seña reserva #{self.reserva_id} - {self.medio} ${self.monto}"

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)


# ===========================================
# BLOQUE 6 — INVENTARIO E INSUMOS
# ===========================================
# ==========================
# INSUMO
# ==========================
class Insumo(models.Model):
    id_insumo = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=150)
    descripcion = models.TextField(blank=True, null=True)
    categoria = models.CharField(max_length=100, blank=True, null=True)
    cantidad = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    precio_unitario = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    proveedor = models.CharField(max_length=150, blank=True, null=True)
    stock_minimo = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    activo = models.BooleanField(default=True)
    fecha_ingreso = models.DateField(auto_now_add=True)

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "insumo"
        indexes = [
            models.Index(fields=["nombre", "categoria"]),
        ]
        constraints = [
            models.CheckConstraint(
                check=models.Q(cantidad__gte=0), name="insumo_cant_no_negativa"
            ),
        ]

    def __str__(self):
        return f"{self.nombre} ({self.cantidad} u.)"

    def clean(self):
        if self.cantidad < 0:
            raise ValidationError({"cantidad": "La cantidad no puede ser negativa."})
        if self.precio_unitario < 0:
            raise ValidationError(
                {"precio_unitario": "El precio unitario no puede ser negativo."}
            )

    def valor_total(self) -> Decimal:
        """Devuelve el valor total del stock de este insumo."""
        return (self.precio_unitario * self.cantidad).quantize(Decimal("0.01"))

    def bajo_stock(self) -> bool:
        """Indica si el insumo está por debajo del nivel mínimo."""
        return self.cantidad <= self.stock_minimo


# ==========================
# MOVIMIENTO DE INSUMO
# ==========================
class MovimientoInsumo(models.Model):
    TIPOS = [
        ("entrada", "Entrada"),
        ("salida", "Salida"),
        ("ajuste", "Ajuste manual"),
    ]

    id_movimiento = models.AutoField(primary_key=True)
    insumo = models.ForeignKey(
        "Insumo", on_delete=models.CASCADE, related_name="movimientos"
    )
    tipo = models.CharField(max_length=10, choices=TIPOS)
    cantidad = models.IntegerField(validators=[MinValueValidator(1)])
    motivo = models.CharField(max_length=255, blank=True, null=True)
    fecha = models.DateTimeField(default=timezone.now)
    creado_por = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_insumo",
    )
    orden_trabajo = models.ForeignKey(
        "OrdenTrabajo",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movimientos_insumo",
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "movimiento_insumo"
        ordering = ["-fecha"]

    def __str__(self):
        return f"[{self.tipo.upper()}] {self.insumo.nombre} x{self.cantidad} ({self.fecha:%d/%m/%Y})"

    def save(self, *args, **kwargs):
        """Persiste el registro; el stock se modifica únicamente desde services.stock."""
        self.full_clean()
        super().save(*args, **kwargs)


# ==========================
# USO DE INSUMO EN OT
# ==========================
class UsoInsumoOT(models.Model):
    id_uso = models.AutoField(primary_key=True)
    orden_trabajo = models.ForeignKey(
        "OrdenTrabajo", on_delete=models.CASCADE, related_name="usos_insumos"
    )
    insumo = models.ForeignKey(
        "Insumo", on_delete=models.PROTECT, related_name="usos_en_ot"
    )
    cantidad = models.IntegerField(validators=[MinValueValidator(1)])
    detalle = models.CharField(max_length=255, blank=True, null=True)
    fecha = models.DateTimeField(default=timezone.now)
    creado_por = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usos_insumo_ot",
    )

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "uso_insumo_ot"

    def __str__(self):
        return f"OT #{self.orden_trabajo.id_ot} — {self.insumo.nombre} x{self.cantidad}"

    def save(self, *args, **kwargs):
        """Persiste el uso; el descuento y el movimiento se crean desde services.stock."""
        self.full_clean()
        super().save(*args, **kwargs)


# ===========================================
# BLOQUE 7 — REPORTES Y AUDITORÍA
# ===========================================
# ==========================
# REPORTES GENERALES
# ==========================
class Reporte(models.Model):
    id_reporte = models.AutoField(primary_key=True)
    titulo = models.CharField(max_length=200)
    descripcion = models.TextField(blank=True, null=True)
    tipo = models.CharField(
        max_length=50,
        choices=[
            ("financiero", "Financiero"),
            ("ventas", "Ventas"),
            ("inventario", "Inventario"),
            ("servicio", "Servicios / OT"),
            ("custom", "Personalizado"),
        ],
        default="custom",
    )
    fecha = models.DateTimeField(auto_now_add=True)
    generado_por = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reportes_generados",
    )

    # Campos opcionales para guardar valores agregados
    valor_total = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    registros_afectados = models.PositiveIntegerField(default=0)

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reporte"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.titulo} ({self.tipo})"

    def resumen(self):
        return f"{self.titulo} — {self.fecha:%d/%m/%Y} — Total: ${self.valor_total:.2f}"

    def actualizar_totales(self, total: Decimal, cantidad: int):
        """Permite actualizar los valores agregados tras generar el reporte."""
        self.valor_total = total.quantize(Decimal("0.01"))
        self.registros_afectados = cantidad
        self.save(update_fields=["valor_total", "registros_afectados", "ultima_modificacion"])


# ==========================
# AUDITORÍA DE SISTEMA
# ==========================
class AuditoriaSistema(models.Model):
    ACCIONES = [
        ("creacion", "Creación"),
        ("modificacion", "Modificación"),
        ("eliminacion", "Eliminación"),
        ("login", "Inicio de sesión"),
        ("logout", "Cierre de sesión"),
        ("error", "Error del sistema"),
        ("otro", "Otro"),
    ]

    id_auditoria = models.AutoField(primary_key=True)
    usuario = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="registros_auditoria",
    )
    accion = models.CharField(max_length=50, choices=ACCIONES)
    modelo_afectado = models.CharField(max_length=100, blank=True, null=True)
    id_registro = models.CharField(max_length=50, blank=True, null=True)
    descripcion = models.TextField(blank=True, null=True)
    ip_origen = models.GenericIPAddressField(blank=True, null=True)
    fecha = models.DateTimeField(default=timezone.now)
    exito = models.BooleanField(default=True)

    # Auditoría propia
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "auditoria_sistema"
        ordering = ["-fecha"]
        verbose_name_plural = "Auditoría del Sistema"
        indexes = [
            models.Index(fields=["accion", "modelo_afectado", "fecha"]),
        ]

    def __str__(self):
        user = self.usuario.username if self.usuario else "Sistema"
        estado = "✅" if self.exito else "❌"
        return f"{estado} {self.accion.upper()} por {user} — {self.fecha:%d/%m/%Y %H:%M}"

    @classmethod
    def registrar(
        cls,
        usuario=None,
        accion="otro",
        modelo=None,
        registro_id=None,
        descripcion=None,
        exito=True,
        ip=None,
    ):
        """Crea una entrada de auditoría fácilmente desde cualquier vista o modelo."""
        cls.objects.create(
            usuario=usuario,
            accion=accion,
            modelo_afectado=modelo,
            id_registro=str(registro_id) if registro_id else None,
            descripcion=descripcion,
            exito=exito,
            ip_origen=ip,
        )


# ====================================
# BLOQUE 8 — CLIENTES y EMPLEADOS
# ====================================
# ==========================
# CLIENTES
# ==========================
class Cliente(models.Model):
    id_cliente = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    dni = models.CharField(
        max_length=8,
        unique=True,
        validators=[
            RegexValidator(
                r"^\d{7,8}$", "El DNI debe tener 7 u 8 dígitos numéricos."
            )
        ],
    )
    cuit = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        unique=True,
        validators=[
            RegexValidator(
                r"^\d{2}-?\d{8}-?\d{1}$",
                "El CUIT debe tener el formato XX-XXXXXXXX-X o 11 dígitos sin guiones.",
            ),
            validar_cuit,
        ],
    )
    telefono = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                r"^\d{8,15}$", "El teléfono debe contener entre 8 y 15 dígitos numéricos."
            )
        ],
    )
    email = models.EmailField(max_length=150, blank=True, null=True)
    direccion = models.CharField(max_length=255, blank=True, null=True)
    fecha_alta = models.DateField(auto_now_add=True)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "cliente"
        indexes = [models.Index(fields=["apellido", "nombre"])]
        ordering = ["apellido", "nombre"]

    def clean(self):
        if self.nombre:
            self.nombre = self.nombre.strip().capitalize()
        if self.apellido:
            self.apellido = self.apellido.strip().capitalize()

    def __str__(self):
        return f"{self.apellido}, {self.nombre}"


# ==========================
# EMPLEADOS
# ==========================
class Empleado(models.Model):
    ROLES = [
        ("Técnico", "Técnico"),
        ("Administrador", "Administrador"),
        ("Ventas", "Ventas"),
        ("Soporte", "Soporte"),
        ("Encargado", "Encargado"),
    ]

    id_empleado = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=100)
    apellido = models.CharField(max_length=100)
    dni = models.CharField(
        max_length=8,
        unique=True,
        validators=[
            RegexValidator(
                r"^\d{7,8}$", "El DNI debe tener 7 u 8 dígitos numéricos."
            )
        ],
    )
    email = models.EmailField(unique=True)
    telefono = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                r"^\d{8,15}$", "El teléfono debe contener entre 8 y 15 dígitos numéricos."
            )
        ],
    )
    direccion = models.CharField(max_length=255, blank=True, null=True)
    rol = models.CharField(max_length=50, choices=ROLES, default="Técnico")
    activo = models.BooleanField(default=True)
    fecha_alta = models.DateField(auto_now_add=True)
    usuario = models.OneToOneField(
        User, on_delete=models.CASCADE, null=True, blank=True, related_name="empleado"
    )

    class Meta:
        db_table = "empleado"
        ordering = ["apellido", "nombre"]

    def clean(self):
        if self.nombre:
            self.nombre = self.nombre.strip().capitalize()
        if self.apellido:
            self.apellido = self.apellido.strip().capitalize()

    def __str__(self):
        return f"{self.apellido}, {self.nombre} — {self.rol}"


# ==================================
# BLOQUE 9 — PROVEEDORES, DISPOSITIVOS y SERVICIOS
# (Nota: Se elimina la definición duplicada de Producto)
# ==================================
# ==========================
# PROVEEDORES
# ==========================
cuit_validator = RegexValidator(
    regex=r"^\d{2}-?\d{8}-?\d{1}$",
    message="El CUIT debe tener el formato XX-XXXXXXXX-X o 11 dígitos sin guiones.",
)


class Proveedor(models.Model):
    id_proveedor = models.AutoField(primary_key=True)
    razon_social = models.CharField(max_length=150)
    cuit = models.CharField(
        max_length=20,
        blank=True,
        null=True,
        unique=True,
        validators=[cuit_validator],
    )
    telefono = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                r"^\d{8,15}$", "El teléfono debe contener entre 8 y 15 dígitos numéricos."
            )
        ],
    )
    email = models.EmailField(max_length=150, blank=True, null=True)
    direccion = models.CharField(max_length=255, blank=True, null=True)
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "proveedor"
        ordering = ["razon_social"]

    def clean(self):
        if self.razon_social:
            self.razon_social = self.razon_social.strip().title()
        if self.email:
            self.email = self.email.strip().lower()

    def __str__(self):
        return self.razon_social


# ==========================
# DISPOSITIVOS
# ==========================
class Dispositivo(models.Model):
    TIPOS_DISPOSITIVO = [
        ("PC Escritorio", "PC de Escritorio"),
        ("Notebook", "Notebook / Laptop"),
        ("All in One", "All in One"),
        ("Servidor", "Servidor / Workstation"),
        ("Consola", "Consola (PS4, PS5, Xbox, etc.)"),
        ("Monitor", "Monitor / Pantalla"),
        ("Placa de Video", "Placa de Video / GPU"),
        ("Motherboard", "Motherboard / Placa Madre"),
        ("Procesador", "Procesador / CPU"),
        ("Memoria RAM", "Memoria RAM"),
        ("Fuente", "Fuente de Alimentación"),
        ("Disco", "Disco (SSD / HDD / M.2)"),
        ("Refrigeración", "Refrigeración (Líquida / Aire)"),
        ("Gabinete", "Gabinete / Case"),
        ("Router", "Router / Módem / Access Point"),
        ("Switch", "Switch de Red"),
        ("NAS", "Servidor NAS / Almacenamiento"),
        ("UPS", "UPS / Estabilizador"),
        ("Capturadora", "Capturadora de Video / Streaming"),
        ("Controlador RGB", "Controlador RGB / Fan Hub"),
        ("Cámara", "Cámara / Webcam"),
        ("Impresora", "Impresora / Plotter"),
        ("Periférico", "Periférico (Mouse, Teclado, Auriculares, etc.)"),
        ("Otro", "Otro tipo de dispositivo"),
    ]

    id_dispositivo = models.AutoField(primary_key=True)
    id_cliente = models.ForeignKey(
        "Cliente", on_delete=models.RESTRICT, db_column="id_cliente", related_name="dispositivos"
    )
    nombre_dispositivo = models.CharField(max_length=150)
    tipo = models.CharField(max_length=50, choices=TIPOS_DISPOSITIVO)
    marca = models.CharField(max_length=255, blank=True, null=True)
    modelo = models.CharField(max_length=100, blank=True, null=True)
    descripcion = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        db_table = "dispositivo"
        ordering = ["id_cliente", "tipo", "marca"]

    def clean(self):
        if self.nombre_dispositivo:
            self.nombre_dispositivo = self.nombre_dispositivo.strip().capitalize()
        if self.marca:
            self.marca = self.marca.strip().title()
        if self.modelo:
            self.modelo = self.modelo.strip().upper()

    def __str__(self):
        return f"{self.nombre_dispositivo} ({self.tipo})"


# ==========================
# SERVICIOS
# ==========================
class Servicio(models.Model):
    id_servicio = models.AutoField(primary_key=True)
    nombre = models.CharField(max_length=150)
    descripcion = models.CharField(max_length=255, blank=True, null=True)
    precio_base = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    activo = models.BooleanField(default=True)

    class Meta:
        db_table = "servicio"
        ordering = ["nombre"]

    def clean(self):
        if self.nombre:
            self.nombre = self.nombre.strip().capitalize()
        if self.precio_base <= 0:
            raise ValidationError("El precio del servicio debe ser mayor que 0.")

    def __str__(self):
        return f"{self.nombre} — ${self.precio_base}"

# ===========================================
# BLOQUE EXTRA — SOLICITUD DE SERVICIO (CORREGIDO)
# ===========================================
from django.core.exceptions import ValidationError

class SolicitudServicio(models.Model):
    """Registro de solicitudes de servicio realizadas por clientes."""

    ESTADOS = [
        ("Pendiente", "Pendiente"),
        ("En proceso", "En proceso"),
        ("Finalizado", "Finalizado"),
        ("Cancelado", "Cancelado"),
    ]

    id_solicitud = models.AutoField(primary_key=True)

    cliente = models.ForeignKey(
        "Cliente",
        on_delete=models.RESTRICT,
        db_column="cliente_id",
        related_name="solicitudes_servicio"
    )
    dispositivo = models.ForeignKey(
        "Dispositivo",
        on_delete=models.SET_NULL,
        db_column="dispositivo_id",
        null=True,
        blank=True,
        related_name="solicitudes_servicio"
    )
    servicio = models.ForeignKey(
        "Servicio",
        on_delete=models.CASCADE,
        db_column="servicio_id",
        related_name="solicitudes_servicio"
    )
    empleado_asignado = models.ForeignKey(
        "Empleado",
        on_delete=models.SET_NULL,
        db_column="empleado_asignado_id",
        null=True,
        blank=True,
        related_name="solicitudes_asignadas"
    )

    fecha_solicitud = models.DateTimeField(default=timezone.now)
    estado = models.CharField(max_length=20, choices=ESTADOS, default="Pendiente")
    observaciones = models.TextField(blank=True, null=True)

    # Auditoría
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    ultima_modificacion = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "solicitud_servicio"
        ordering = ["-fecha_solicitud"]
        verbose_name = "Solicitud de Servicio"
        verbose_name_plural = "Solicitudes de Servicio"


    def __str__(self):
        return f"Solicitud #{self.id_solicitud} — {self.estado}"

    def clean(self):
        """Validaciones de coherencia."""
        if hasattr(self.cliente, "activo") and not self.cliente.activo:
            raise ValidationError("El cliente está inactivo y no puede generar solicitudes.")
        if hasattr(self.servicio, "activo") and not self.servicio.activo:
            raise ValidationError("El servicio seleccionado está inactivo.")
