from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.validators import RegexValidator, EmailValidator
from django.core.exceptions import ValidationError
from decimal import Decimal, ROUND_HALF_UP
from .models import (
    Cliente, Empleado, Producto, Servicio, Dispositivo,
    OrdenTrabajo, Factura, Pago, Caja, MovimientoCaja,
    SolicitudServicio, Insumo, MovimientoInsumo, UsoInsumoOT, Proveedor, Reserva,
    SenaReserva
)
from NoctisApp.services.productos import stock_disponible_producto
import re

# ==========================
# Helpers de estilo
# ==========================
from django import forms

def form_control(widget=forms.TextInput, **attrs):
    """
    Devuelve un widget con clase 'form-control'.
    🔹 Si se pasa un string como primer argumento, se toma como placeholder.
    Ejemplo válido:
        form_control("Ej: Nombre del cliente")
        form_control(forms.EmailInput, placeholder="correo@ejemplo.com")
    """
    # Si el primer parámetro es un string, se interpreta como placeholder
    if isinstance(widget, str):
        placeholder = widget
        widget = forms.TextInput
        attrs["placeholder"] = placeholder

    default = {"class": "form-control"}
    default.update(attrs)
    return widget(attrs=default)


def form_select(**attrs):
    """
    Devuelve un widget <select> con clase 'form-select'.
    Permite agregar atributos adicionales (por ejemplo, estilos inline).
    """
    default = {"class": "form-select"}
    default.update(attrs)
    return forms.Select(attrs=default)


# ==========================
# USUARIOS
# ==========================
class RegistroUsuarioForm(UserCreationForm):
    """Formulario para registrar usuarios del sistema."""
    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


# ==========================
# CLIENTES
# ==========================
class ClienteForm(forms.ModelForm):
    class Meta:
        model = Cliente
        fields = [
            "nombre", "apellido", "dni", "cuit", "email",
            "telefono", "direccion", "activo"
        ]
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej: Juan"}),
            "apellido": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej: Pérez"}),
            "dni": forms.TextInput(attrs={"class": "form-control", "maxlength": "8", "placeholder": "Solo números"}),
            "cuit": forms.TextInput(attrs={"class": "form-control", "placeholder": "XX-XXXXXXXX-X (opcional)"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "correo@ejemplo.com"}),
            "telefono": forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej: 3874888020"}),
            "direccion": forms.TextInput(attrs={"class": "form-control", "placeholder": "Calle 123 - Ciudad"}),
            "activo": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_nombre(self):
        nombre = (self.cleaned_data.get("nombre") or "").strip()
        return nombre.capitalize()

    def clean_apellido(self):
        apellido = (self.cleaned_data.get("apellido") or "").strip()
        return apellido.capitalize()

    def clean_dni(self):
        dni = self.cleaned_data.get("dni") or ""
        if not dni.isdigit():
            raise forms.ValidationError("❌ El DNI debe contener solo números.")
        if len(dni) != 8:
            raise forms.ValidationError("❌ El DNI debe tener exactamente 8 dígitos.")
        if Cliente.objects.filter(dni=dni).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(
                "Ya existe un cliente con este DNI. Seleccione Cliente registrado."
            )
        return dni

    def clean_cuit(self):
        cuit = self.cleaned_data.get("cuit")
        if not cuit:
            return None
        digitos = "".join(filter(str.isdigit, cuit))
        con_guiones = f"{digitos[:2]}-{digitos[2:10]}-{digitos[10:]}"
        if (
            Cliente.objects.filter(cuit__in=[digitos, con_guiones])
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError(
                "Ya existe un cliente con este CUIT. Seleccione Cliente registrado."
            )
        return digitos

    def clean_telefono(self):
        telefono = self.cleaned_data.get("telefono") or ""
        if not telefono.isdigit():
            raise forms.ValidationError("❌ El número de teléfono debe contener solo números.")
        if len(telefono) != 10:
            raise forms.ValidationError("❌ El teléfono debe tener exactamente 10 dígitos (formato argentino).")
        return telefono

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip()
        if not email:
            raise forms.ValidationError("❌ Debe ingresar un correo electrónico.")
        if Cliente.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("❌ Ya existe un cliente registrado con este correo.")
        return email.lower()

    def clean(self):
        cleaned_data = super().clean()
        if self.instance and not self.instance.activo:
            raise forms.ValidationError("❌ No se pueden modificar los datos de un cliente inactivo.")
        return cleaned_data


class ClienteVentaForm(ClienteForm):
    """Reutiliza las validaciones de Cliente sin exponer el estado activo."""

    class Meta(ClienteForm.Meta):
        fields = [
            "nombre",
            "apellido",
            "dni",
            "cuit",
            "email",
            "telefono",
            "direccion",
        ]


class ReservaForm(forms.ModelForm):
    MODALIDADES_CLIENTE = [
        ("registrado", "Cliente registrado"),
        ("nuevo", "Cliente nuevo"),
    ]
    modalidad_cliente = forms.ChoiceField(
        choices=MODALIDADES_CLIENTE,
        initial="registrado",
        widget=forms.RadioSelect(attrs={"class": "form-check-input modalidad-cliente"}),
    )
    cliente = forms.ModelChoiceField(
        queryset=Cliente.objects.none(),
        required=False,
        widget=form_select(),
    )
    con_sena = forms.BooleanField(
        required=False,
        label="Registrar seña",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    sena_monto = forms.DecimalField(
        required=False,
        min_value=Decimal("0.01"),
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "min": "0.01", "step": "0.01"}
        ),
    )
    sena_medio = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.MEDIOS[:3],
        widget=form_select(),
    )
    sena_tipo_tarjeta = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.TIPOS_TARJETA,
        widget=form_select(),
    )
    sena_banco_emisor = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.BANCOS_TARJETA,
        widget=form_select(),
    )
    sena_marca_tarjeta = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.MARCAS_TARJETA,
        widget=form_select(),
    )
    sena_cuotas = forms.IntegerField(
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "1"}),
    )
    sena_porcentaje_recargo = forms.DecimalField(
        required=False,
        min_value=Decimal("0.00"),
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "min": "0", "step": "0.01"}
        ),
    )
    sena_referencia = forms.CharField(
        required=False,
        max_length=150,
        widget=form_control("Referencia / autorización opcional"),
    )

    class Meta:
        model = Reserva
        fields = [
            "modalidad_cliente",
            "cliente",
            "producto",
            "producto_nombre_snapshot",
            "origen",
            "cantidad",
            "precio_referencia",
            "fecha_limite",
            "observaciones",
            "con_sena",
            "sena_monto",
            "sena_medio",
            "sena_tipo_tarjeta",
            "sena_banco_emisor",
            "sena_marca_tarjeta",
            "sena_cuotas",
            "sena_porcentaje_recargo",
            "sena_referencia",
        ]
        widgets = {
            "producto": form_select(),
            "producto_nombre_snapshot": form_control(
                "Nombre o descripción histórica"
            ),
            "origen": form_select(),
            "cantidad": forms.NumberInput(
                attrs={"class": "form-control", "min": "1", "step": "1"}
            ),
            "precio_referencia": forms.NumberInput(
                attrs={"class": "form-control", "min": "0.01", "step": "0.01"}
            ),
            "fecha_limite": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "observaciones": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cliente"].queryset = Cliente.objects.filter(activo=True)
        self.fields["producto"].queryset = Producto.objects.filter(activo=True)
        self.fields["producto"].required = False
        self.fields["producto_nombre_snapshot"].required = False

    def clean(self):
        cleaned = super().clean()
        modalidad = cleaned.get("modalidad_cliente")
        cliente = cleaned.get("cliente")
        if modalidad == "registrado" and not cliente:
            self.add_error("cliente", "Debe seleccionar un cliente registrado.")
        if modalidad == "nuevo" and cliente:
            self.add_error(
                "cliente",
                "No seleccione un cliente registrado en modalidad Cliente nuevo.",
            )

        origen = cleaned.get("origen")
        producto = cleaned.get("producto")
        descripcion = (cleaned.get("producto_nombre_snapshot") or "").strip()
        if origen == "PRODUCTO_FISICO" and not producto:
            self.add_error("producto", "Debe seleccionar un producto físico.")
        if not producto and not descripcion:
            self.add_error(
                "producto_nombre_snapshot",
                "Debe indicar una descripción cuando no selecciona un producto.",
            )

        if not cleaned.get("con_sena"):
            for campo in (
                "sena_monto",
                "sena_medio",
                "sena_tipo_tarjeta",
                "sena_banco_emisor",
                "sena_marca_tarjeta",
                "sena_cuotas",
                "sena_porcentaje_recargo",
                "sena_referencia",
            ):
                cleaned[campo] = None
            return cleaned

        monto = cleaned.get("sena_monto")
        medio = cleaned.get("sena_medio")
        if monto is None:
            self.add_error("sena_monto", "Debe indicar el importe de la seña.")
        cantidad = cleaned.get("cantidad")
        precio = cleaned.get("precio_referencia")
        if monto is not None and cantidad and precio:
            subtotal = (precio * cantidad).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            total = subtotal + (subtotal * Decimal("0.21")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if monto > total:
                self.add_error(
                    "sena_monto", "La seña no puede superar el total estimado."
                )
        if medio not in {"Efectivo", "Transferencia", "Tarjeta"}:
            self.add_error("sena_medio", "Debe seleccionar un medio de seña.")
        if medio == "Tarjeta":
            for campo in (
                "sena_tipo_tarjeta",
                "sena_banco_emisor",
                "sena_marca_tarjeta",
            ):
                if not cleaned.get(campo):
                    self.add_error(campo, "Este campo es obligatorio para tarjeta.")
            if cleaned.get("sena_tipo_tarjeta") == "Debito":
                cleaned["sena_cuotas"] = 1
                cleaned["sena_porcentaje_recargo"] = Decimal("0.00")
            else:
                if not cleaned.get("sena_cuotas"):
                    self.add_error("sena_cuotas", "Debe indicar las cuotas.")
                if cleaned.get("sena_porcentaje_recargo") is None:
                    cleaned["sena_porcentaje_recargo"] = Decimal("0.00")
        return cleaned

    def datos_sena(self):
        if not self.cleaned_data.get("con_sena"):
            return None
        return {
            "monto": self.cleaned_data.get("sena_monto"),
            "medio": self.cleaned_data.get("sena_medio"),
            "referencia": self.cleaned_data.get("sena_referencia"),
            "datos_tarjeta": {
                "tipo_tarjeta": self.cleaned_data.get("sena_tipo_tarjeta"),
                "banco_emisor": self.cleaned_data.get("sena_banco_emisor"),
                "marca_tarjeta": self.cleaned_data.get("sena_marca_tarjeta"),
                "cuotas": self.cleaned_data.get("sena_cuotas"),
                "porcentaje_recargo": self.cleaned_data.get(
                    "sena_porcentaje_recargo"
                ),
            },
        }


class CamposResolucionSenaForm(forms.Form):
    resolucion_sena = forms.ChoiceField(
        required=False,
        widget=form_select(),
    )
    importe_devuelto = forms.DecimalField(
        required=False,
        min_value=Decimal("0.01"),
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "min": "0.01", "step": "0.01"}
        ),
    )
    medio_devolucion = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + SenaReserva.MEDIOS_DEVOLUCION,
        widget=form_select(),
    )
    referencia_devolucion = forms.CharField(
        required=False,
        max_length=150,
        widget=form_control("Referencia de devolución"),
    )
    motivo_resolucion = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(self, *args, sena, permitir_pendiente, **kwargs):
        self.sena = sena
        super().__init__(*args, **kwargs)
        opciones = [
            ("", "-- Seleccione --"),
            ("DEVUELTA", "Devuelta"),
            ("RETENIDA", "Retenida"),
        ]
        if permitir_pendiente:
            opciones.append(("PENDIENTE", "Pendiente"))
        self.fields["resolucion_sena"].choices = opciones

    def clean(self):
        cleaned = super().clean()
        if not self.sena:
            return cleaned

        resolucion = cleaned.get("resolucion_sena")
        if not resolucion:
            self.add_error(
                "resolucion_sena",
                "Debe indicar qué ocurrirá con la seña.",
            )
            return cleaned

        if resolucion == "DEVUELTA":
            importe = cleaned.get("importe_devuelto")
            medio = cleaned.get("medio_devolucion")
            referencia = (cleaned.get("referencia_devolucion") or "").strip()
            if importe is None:
                self.add_error(
                    "importe_devuelto",
                    "Debe indicar el importe devuelto.",
                )
            elif importe > self.sena.monto:
                self.add_error(
                    "importe_devuelto",
                    "El importe devuelto no puede superar el importe recibido.",
                )
            if medio not in dict(SenaReserva.MEDIOS_DEVOLUCION):
                self.add_error(
                    "medio_devolucion",
                    "Debe seleccionar el medio de devolución.",
                )
            if medio in {"Transferencia", "Tarjeta"} and not referencia:
                self.add_error(
                    "referencia_devolucion",
                    "Debe indicar una referencia para la devolución no efectiva.",
                )
            if not (cleaned.get("motivo_resolucion") or "").strip():
                self.add_error(
                    "motivo_resolucion",
                    "Debe indicar el motivo de la devolución.",
                )
        elif resolucion == "RETENIDA":
            if not (cleaned.get("motivo_resolucion") or "").strip():
                self.add_error(
                    "motivo_resolucion",
                    "Debe indicar el motivo de la retención.",
                )
        return cleaned


class ReservaCancelacionForm(CamposResolucionSenaForm):
    motivo = forms.CharField(
        max_length=255,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": 3, "required": True}
        ),
    )

    def __init__(self, *args, reserva, **kwargs):
        self.reserva = reserva
        super().__init__(
            *args,
            sena=getattr(reserva, "sena", None),
            permitir_pendiente=True,
            **kwargs,
        )


class ReservaResolucionSenaForm(CamposResolucionSenaForm):
    def __init__(self, *args, reserva, **kwargs):
        self.reserva = reserva
        super().__init__(
            *args,
            sena=getattr(reserva, "sena", None),
            permitir_pendiente=False,
            **kwargs,
        )


class ProductoRecibidoChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, producto):
        disponible = stock_disponible_producto(producto)
        return (
            f"{producto.nombre} — stock físico: {producto.stock}; "
            f"disponible: {disponible}"
        )


class ReservaAsociacionProductoForm(forms.Form):
    producto = ProductoRecibidoChoiceField(
        queryset=Producto.objects.none(),
        widget=form_select(),
        empty_label="-- Seleccione un producto recibido --",
    )

    def __init__(self, *args, reserva, **kwargs):
        self.reserva = reserva
        super().__init__(*args, **kwargs)
        productos_compatibles = [
            producto.pk
            for producto in Producto.objects.filter(activo=True)
            if stock_disponible_producto(producto) >= reserva.cantidad
        ]
        self.fields["producto"].queryset = Producto.objects.filter(
            pk__in=productos_compatibles,
            activo=True,
        )


class ReservaConversionForm(forms.Form):
    medio_saldo = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.MEDIOS[:3],
        widget=form_select(),
    )
    referencia_saldo = forms.CharField(
        required=False,
        max_length=150,
        widget=form_control("Referencia opcional"),
    )
    tipo_tarjeta = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.TIPOS_TARJETA,
        widget=form_select(),
    )
    banco_emisor = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.BANCOS_TARJETA,
        widget=form_select(),
    )
    marca_tarjeta = forms.ChoiceField(
        required=False,
        choices=[("", "-- Seleccione --")] + Pago.MARCAS_TARJETA,
        widget=form_select(),
    )
    cuotas = forms.IntegerField(
        required=False,
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": "1"}),
    )
    porcentaje_recargo = forms.DecimalField(
        required=False,
        min_value=Decimal("0.00"),
        decimal_places=2,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "min": "0", "step": "0.01"}
        ),
    )

    def __init__(self, *args, reserva, **kwargs):
        self.reserva = reserva
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned = super().clean()
        sena = getattr(self.reserva, "sena", None)
        saldo = self.reserva.total_estimado - (
            sena.monto if sena else Decimal("0.00")
        )
        if saldo <= 0:
            return cleaned
        medio = cleaned.get("medio_saldo")
        if medio not in {"Efectivo", "Transferencia", "Tarjeta"}:
            self.add_error("medio_saldo", "Debe seleccionar el medio para el saldo.")
        if medio == "Tarjeta":
            for campo in ("tipo_tarjeta", "banco_emisor", "marca_tarjeta"):
                if not cleaned.get(campo):
                    self.add_error(campo, "Este campo es obligatorio para tarjeta.")
            if cleaned.get("tipo_tarjeta") == "Debito":
                cleaned["cuotas"] = 1
                cleaned["porcentaje_recargo"] = Decimal("0.00")
            else:
                if not cleaned.get("cuotas"):
                    self.add_error("cuotas", "Debe indicar las cuotas.")
                if cleaned.get("porcentaje_recargo") is None:
                    cleaned["porcentaje_recargo"] = Decimal("0.00")
        return cleaned

    def datos_tarjeta(self):
        return {
            "tipo_tarjeta": self.cleaned_data.get("tipo_tarjeta"),
            "banco_emisor": self.cleaned_data.get("banco_emisor"),
            "marca_tarjeta": self.cleaned_data.get("marca_tarjeta"),
            "cuotas": self.cleaned_data.get("cuotas"),
            "porcentaje_recargo": self.cleaned_data.get("porcentaje_recargo"),
        }

# ==========================
# DISPOSITIVOS
# ==========================
class DispositivoForm(forms.ModelForm):
    class Meta:
        model = Dispositivo
        fields = [
            "id_cliente",
            "nombre_dispositivo",
            "tipo",
            "marca",
            "modelo",
            "descripcion",
        ]
        widgets = {
            "id_cliente": forms.Select(attrs={"class": "form-select"}),
            "nombre_dispositivo": forms.TextInput(attrs={"class": "form-control"}),
            "tipo": forms.Select(attrs={"class": "form-select"}),
            "marca": forms.TextInput(attrs={"class": "form-control"}),
            "modelo": forms.TextInput(attrs={"class": "form-control"}),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def clean_id_cliente(self):
        cliente = self.cleaned_data.get("id_cliente")
        if cliente and not cliente.activo:
            raise ValidationError("❌ No se puede asignar un dispositivo a un cliente inactivo.")
        return cliente

    def clean_nombre_dispositivo(self):
        nombre = self.cleaned_data.get("nombre_dispositivo", "").strip()
        if not nombre:
            raise ValidationError("El nombre del dispositivo es obligatorio.")
        return nombre.capitalize()

    def clean_tipo(self):
        tipo = self.cleaned_data.get("tipo", "").strip()
        if tipo not in dict(Dispositivo.TIPOS_DISPOSITIVO).keys():
            raise ValidationError("Tipo de dispositivo inválido.")
        return tipo

    def clean_marca(self):
        marca = self.cleaned_data.get("marca", "").strip()
        if not marca:
            raise ValidationError("La marca es obligatoria.")
        return marca.capitalize()

    def clean_modelo(self):
        modelo = self.cleaned_data.get("modelo", "").strip()
        return modelo.capitalize() if modelo else ""

    def clean(self):
        cleaned_data = super().clean()
        cliente = cleaned_data.get("id_cliente")
        nombre = cleaned_data.get("nombre_dispositivo")

        if cliente and nombre:
            duplicado = Dispositivo.objects.filter(
                id_cliente=cliente,
                nombre_dispositivo__iexact=nombre
            ).exclude(pk=self.instance.pk)
            if duplicado.exists():
                raise ValidationError(
                    f"⚠️ Ya existe un dispositivo con el nombre '{nombre}' para este cliente."
                )
        return cleaned_data

# ==========================
# EMPLEADOS
# ==========================
import re
from django import forms
from django.core.exceptions import ValidationError
from .models import Empleado

class EmpleadoForm(forms.ModelForm):
    class Meta:
        model = Empleado
        fields = [
            "nombre", "apellido", "dni", "email",
            "telefono", "direccion", "rol", "activo"
        ]
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "form-control"}),
            "apellido": forms.TextInput(attrs={"class": "form-control"}),
            "dni": forms.TextInput(attrs={"class": "form-control", "maxlength": "8"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "telefono": forms.TextInput(attrs={"class": "form-control"}),
            "direccion": forms.TextInput(attrs={"class": "form-control"}),
            "rol": forms.Select(attrs={"class": "form-select"}),
            "activo": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_nombre(self):
        return self.cleaned_data["nombre"].strip().capitalize()

    def clean_apellido(self):
        return self.cleaned_data["apellido"].strip().capitalize()

    def clean_dni(self):
        dni = self.cleaned_data["dni"].strip()
        if not dni.isdigit():
            raise ValidationError("❌ El DNI debe contener solo números.")
        if len(dni) not in (7, 8):
            raise ValidationError("❌ El DNI debe tener 7 u 8 dígitos.")
        return dni

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        # 🔹 Evitar conflicto con el mismo registro al editar
        if Empleado.objects.filter(email=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("❌ Ya existe un empleado registrado con este correo electrónico.")
        return email

    def clean_telefono(self):
        telefono = self.cleaned_data.get("telefono", "").strip()
        if telefono and not re.match(r"^\d{10,11}$", telefono):
            raise ValidationError("❌ El teléfono debe contener solo números (10 a 11 dígitos).")
        return telefono

    def clean(self):
        cleaned_data = super().clean()
        if self.instance and not self.instance.activo:
            raise ValidationError("❌ No se pueden modificar los datos de un empleado inactivo.")
        return cleaned_data



# ==========================
# PRODUCTOS
# ==========================
class ProductoForm(forms.ModelForm):
    class Meta:
        model = Producto
        fields = ["nombre", "id_proveedor", "precio_lista", "stock", "descripcion"]
        widgets = {
            "nombre": form_control(),
            "id_proveedor": form_select(),
            "precio_lista": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0"}
            ),
            "stock": forms.NumberInput(
                attrs={"class": "form-control", "min": "0"}
            ),
            "descripcion": forms.Textarea(
                attrs={"class": "form-control", "rows": 3, "placeholder": "Detalles opcionales del producto..."}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["stock"].disabled = True
            self.fields["stock"].help_text = "Use Ajustar stock para modificar existencias."

    def clean_nombre(self):
        """Evita nombres duplicados y normaliza capitalización."""
        nombre = self.cleaned_data.get("nombre", "").strip().capitalize()
        if Producto.objects.filter(nombre__iexact=nombre).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Ya existe un producto con este nombre.")
        return nombre

    def clean_precio_lista(self):
        """Valida que el precio no sea negativo o nulo."""
        precio = self.cleaned_data.get("precio_lista")
        if precio is not None and precio <= 0:
            raise forms.ValidationError("El precio debe ser mayor a 0.")
        return precio

    def clean_stock(self):
        """Valida que el stock no sea negativo."""
        stock = self.cleaned_data.get("stock")
        if stock is not None and stock < 0:
            raise forms.ValidationError("El stock no puede ser negativo.")
        return stock


class AjusteStockProductoForm(forms.Form):
    tipo = forms.ChoiceField(
        choices=[("entrada", "Entrada"), ("salida", "Salida")], widget=form_select()
    )
    cantidad = forms.IntegerField(
        min_value=1, widget=forms.NumberInput(attrs={"class": "form-control", "min": 1})
    )
    motivo = forms.CharField(
        max_length=255,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "Motivo obligatorio"}
        ),
    )


# ==========================
# SERVICIOS
# ==========================
class ServicioForm(forms.ModelForm):
    class Meta:
        model = Servicio
        fields = ["nombre", "descripcion", "precio_base"]
        widgets = {
            "nombre": form_control(),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "precio_base": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
        }

    def clean_precio_base(self):
        precio = self.cleaned_data.get("precio_base")
        if precio is None or precio <= 0:
            raise forms.ValidationError("❌ El precio base debe ser mayor que 0.")
        return precio


class SolicitudServicioForm(forms.ModelForm):
    class Meta:
        model = SolicitudServicio
        fields = ["cliente", "dispositivo", "servicio", "empleado_asignado", "estado", "observaciones"]
        widgets = {
            "cliente": form_select(),
            "dispositivo": form_select(),
            "servicio": form_select(),
            "empleado_asignado": form_select(),
            "estado": form_select(),
            "observaciones": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cliente"].queryset = Cliente.objects.filter(activo=True)
        self.fields["empleado_asignado"].queryset = Empleado.objects.filter(activo=True)
        self.fields["servicio"].queryset = Servicio.objects.filter(activo=True)
        self.fields["empleado_asignado"].label_from_instance = lambda e: f"{e.apellido}, {e.nombre} ({e.rol})"

        if "cliente" in self.data:
            try:
                cliente_id = int(self.data.get("cliente"))
                self.fields["dispositivo"].queryset = Dispositivo.objects.filter(id_cliente=cliente_id)
            except (ValueError, TypeError):
                self.fields["dispositivo"].queryset = Dispositivo.objects.none()
        elif self.instance.pk:
            self.fields["dispositivo"].queryset = Dispositivo.objects.filter(id_cliente=self.instance.cliente)
        else:
            self.fields["dispositivo"].queryset = Dispositivo.objects.none()

    def clean(self):
        cleaned = super().clean()
        cliente = cleaned.get("cliente")
        dispositivo = cleaned.get("dispositivo")
        if cliente and dispositivo and dispositivo.id_cliente_id != cliente.pk:
            self.add_error(
                "dispositivo", "El dispositivo seleccionado no pertenece al cliente."
            )
        return cleaned


# ==========================
# ÓRDENES DE TRABAJO
# ==========================
class OrdenTrabajoForm(forms.ModelForm):
    class Meta:
        model = OrdenTrabajo
        fields = [
            "id_cliente",
            "id_dispositivo",
            "id_empleado",
            "estado",
            "diagnostico",
            "observaciones",
        ]
        widgets = {
            "id_cliente": forms.Select(attrs={"class": "form-select"}),
            "id_dispositivo": forms.Select(attrs={"class": "form-select"}),
            "id_empleado": forms.Select(attrs={"class": "form-select"}),
            "estado": forms.Select(attrs={"class": "form-select"}),
            "diagnostico": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "observaciones": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # 🔹 Solo mostrar clientes activos
        self.fields["id_cliente"].queryset = Cliente.objects.filter(activo=True)

        # 🔹 Mostrar empleados activos
        self.fields["id_empleado"].queryset = Empleado.objects.filter(activo=True)

        # 🔹 Agregar nombre completo y rol al listado de empleados
        self.fields["id_empleado"].label_from_instance = lambda obj: (
            f"{obj.apellido}, {obj.nombre} — ({obj.rol})"
        )

        if not self.instance.pk:
            self.fields["estado"].choices = [("Pendiente", "Pendiente")]

        # 🔹 Si hay cliente seleccionado, mostrar solo sus dispositivos
        if "id_cliente" in self.data:
            try:
                cliente_id = int(self.data.get("id_cliente"))
                self.fields["id_dispositivo"].queryset = Dispositivo.objects.filter(
                    id_cliente=cliente_id
                )
            except (ValueError, TypeError):
                self.fields["id_dispositivo"].queryset = Dispositivo.objects.none()
        elif self.instance.pk:
            self.fields["id_dispositivo"].queryset = Dispositivo.objects.filter(
                id_cliente=self.instance.id_cliente
            )
        else:
            self.fields["id_dispositivo"].queryset = Dispositivo.objects.none()

    def clean(self):
        """Validaciones de coherencia para la orden de trabajo."""
        cleaned_data = super().clean()
        cliente = cleaned_data.get("id_cliente")
        dispositivo = cleaned_data.get("id_dispositivo")
        empleado = cleaned_data.get("id_empleado")

        if cliente and not cliente.activo:
            raise ValidationError("❌ El cliente seleccionado está inactivo.")
        if not dispositivo:
            raise ValidationError("❌ Debe seleccionar un dispositivo del cliente.")
        if cliente and dispositivo.id_cliente_id != cliente.pk:
            self.add_error(
                "id_dispositivo",
                "El dispositivo seleccionado no pertenece al cliente indicado.",
            )
        if not empleado:
            raise ValidationError("❌ Debe asignar un empleado responsable.")

        return cleaned_data


# ==========================
# FACTURAS
# ==========================
class FacturaForm(forms.ModelForm):
    """Formulario de creación y edición de facturas."""

    class Meta:
        model = Factura
        fields = [
            "id_cliente",
            "id_ot",
            "punto_venta",
            "nro_comprobante",
            "id_solicitud"
        ]
        widgets = {
            "id_cliente": form_select(),
            "id_ot": form_select(),
            "punto_venta": forms.NumberInput(attrs={
                "class": "form-control",
                "placeholder": "Ej. 1",
                "min": 1
            }),
            "nro_comprobante": forms.NumberInput(attrs={
                "class": "form-control",
                "placeholder": "Ej. 00000001",
                "min": 1
            }),
        }

    def clean(self):
        """Valida que exista un solo origen facturable."""
        cleaned_data = super().clean()
        if bool(cleaned_data.get("id_ot")) == bool(cleaned_data.get("id_solicitud")):
            raise forms.ValidationError("Seleccione una OT o una solicitud finalizada.")
        return cleaned_data


class PagoForm(forms.ModelForm):
    class Meta:
        model = Pago
        fields = [
            "monto",
            "medio",
            "tipo_tarjeta",
            "banco_emisor",
            "marca_tarjeta",
            "cuotas",
            "porcentaje_recargo",
            "referencia",
        ]
        widgets = {
            "monto": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0.01"}),
            "medio": form_select(),
            "tipo_tarjeta": form_select(),
            "banco_emisor": form_select(),
            "marca_tarjeta": form_select(),
            "cuotas": forms.NumberInput(attrs={"class": "form-control", "min": "1", "step": "1"}),
            "porcentaje_recargo": forms.NumberInput(attrs={"class": "form-control", "min": "0", "step": "0.01"}),
            "referencia": form_control("Referencia opcional"),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("medio") != "Tarjeta":
            for campo in (
                "tipo_tarjeta",
                "banco_emisor",
                "marca_tarjeta",
                "cuotas",
                "porcentaje_recargo",
            ):
                cleaned[campo] = None
        return cleaned

# ==========================
# CAJA
# ==========================
class CajaForm(forms.ModelForm):
    class Meta:
        model = Caja
        fields = ["nombre", "descripcion", "saldo_inicial", "habilitada"]
        widgets = {
            "nombre": form_control("Ej: Caja Principal"),
            "descripcion": forms.Textarea(
                attrs={"class": "form-control", "rows": 2, "placeholder": "Descripción breve"}
            ),
            "saldo_inicial": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "placeholder": "0.00"}
            ),
            "habilitada": forms.CheckboxInput(attrs={"class": "form-check-input ms-1"}),
        }

    def clean_saldo_inicial(self):
        saldo = self.cleaned_data.get("saldo_inicial")
        if saldo is None or saldo < 0:
            raise forms.ValidationError("El saldo inicial no puede ser negativo.")
        return saldo


class MovimientoCajaForm(forms.ModelForm):
    class Meta:
        model = MovimientoCaja
        fields = ["tipo", "descripcion", "monto", "fecha"]
        widgets = {
            "tipo": form_select(),
            "descripcion": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Ej: Venta de producto / Compra a proveedor",
            }),
            "monto": forms.NumberInput(attrs={
                "class": "form-control",
                "step": "0.01",
                "placeholder": "Monto en pesos",
            }),
            "fecha": forms.DateTimeInput(attrs={
                "class": "form-control",
                "type": "datetime-local",
            }),
        }

    def clean_monto(self):
        monto = self.cleaned_data.get("monto")
        if monto is None or monto <= 0:
            raise forms.ValidationError("El monto debe ser mayor a 0.")
        return monto


# ==========================
# INVENTARIO / INSUMOS
# ==========================
class InsumoForm(forms.ModelForm):
    class Meta:
        model = Insumo
        fields = [
            "nombre", "descripcion", "categoria", "cantidad",
            "stock_minimo", "precio_unitario", "proveedor", "activo"
        ]
        widgets = {
            "nombre": form_control(),
            "categoria": form_control(),
            "proveedor": form_control(),
            "descripcion": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "cantidad": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "stock_minimo": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "precio_unitario": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": 0}
            ),
            "activo": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class MovimientoInsumoForm(forms.ModelForm):
    class Meta:
        model = MovimientoInsumo
        fields = ["insumo", "tipo", "cantidad", "motivo", "orden_trabajo"]
        widgets = {
            "insumo": form_select(),
            "tipo": form_select(),
            "cantidad": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "motivo": form_control(),
            "orden_trabajo": form_select(),
        }

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get("tipo")
        insumo = cleaned.get("insumo")
        cantidad = cleaned.get("cantidad") or 0
        if tipo == "salida" and insumo and insumo.cantidad < cantidad:
            raise ValidationError(f"Stock insuficiente. Disponible: {insumo.cantidad}")
        return cleaned


class ReabrirCajaForm(forms.Form):
    caja = forms.ModelChoiceField(
        queryset=Caja.objects.none(),
        label="Seleccionar Caja para Reabrir",
        empty_label="-- Seleccione una caja --",
        widget=forms.Select(attrs={
            "class": "form-select shadow-sm",
            "style": "max-width: 400px;"
        })
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["caja"].queryset = Caja.objects.filter(habilitada=False)


class UsoInsumoOTForm(forms.ModelForm):
    class Meta:
        model = UsoInsumoOT
        fields = ["orden_trabajo", "insumo", "cantidad", "detalle"]
        widgets = {
            "orden_trabajo": form_select(),
            "insumo": form_select(),
            "cantidad": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "detalle": form_control(),
        }

# ==========================
# PROVEEDORES
# ==========================
class ProveedorForm(forms.ModelForm):
    class Meta:
        model = Proveedor
        fields = ["razon_social", "cuit", "telefono", "email", "direccion"]
        widgets = {
            "razon_social": forms.TextInput(attrs={"class": "form-control shadow-sm"}),
            "cuit": forms.TextInput(attrs={"class": "form-control shadow-sm"}),
            "telefono": forms.TextInput(attrs={"class": "form-control shadow-sm"}),
            "email": forms.EmailInput(attrs={"class": "form-control shadow-sm"}),
            "direccion": forms.TextInput(attrs={"class": "form-control shadow-sm"}),
        }

    def clean_cuit(self):
        cuit = self.cleaned_data.get("cuit")
        if not cuit:
            return cuit

        cuit = re.sub(r"[-\s]", "", cuit)
        if not re.match(r"^\d{11}$", cuit):
            raise forms.ValidationError(
                "El CUIT debe contener exactamente 11 dígitos numéricos."
            )

        coeficientes = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]
        suma = sum(int(cuit[i]) * coeficientes[i] for i in range(10))
        resto = suma % 11
        verificador = 11 - resto if resto else 0
        if verificador == 11:
            verificador = 0
        elif verificador == 10:
            verificador = 9

        if verificador != int(cuit[-1]):
            raise forms.ValidationError(
                "El CUIT no supera la validación del dígito verificador."
            )
        return cuit
