from django.db import migrations
from django.db.models import Q


def reparar_snapshots(apps, schema_editor):
    FacturaProducto = apps.get_model("NoctisApp", "FacturaProducto")
    items = FacturaProducto.objects.filter(
        Q(descripcion__isnull=True) | Q(descripcion="") | Q(descripcion="Venta directa"),
        id_factura__tipo="directa",
    ).select_related("id_producto")
    for item in items.iterator():
        item.descripcion = item.id_producto.nombre
        item.save(update_fields=["descripcion"])


class Migration(migrations.Migration):
    dependencies = [
        ("NoctisApp", "0010_pago_banco_emisor_pago_cuotas_pago_importe_base_and_more"),
    ]

    operations = [
        migrations.RunPython(reparar_snapshots, migrations.RunPython.noop),
    ]
