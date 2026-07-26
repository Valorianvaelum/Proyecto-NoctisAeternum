# ==========================================
# signals.py — Sincronización User ↔ Empleado (sin creación automática)
# ==========================================

from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from NoctisApp.models import Empleado


@receiver(post_save, sender=User)
def sincronizar_empleado_con_usuario(sender, instance, created, **kwargs):
    """
    Sincroniza automáticamente los datos básicos del Empleado
    cuando se actualiza el User correspondiente.
    No crea nuevos empleados automáticamente.
    """

    try:
        empleado = Empleado.objects.get(usuario=instance)

        # 🔹 Actualiza solo si hay cambios relevantes
        cambios = False

        if instance.email and instance.email != empleado.email:
            empleado.email = instance.email
            cambios = True

        if instance.first_name and instance.first_name != empleado.nombre:
            empleado.nombre = instance.first_name
            cambios = True

        if instance.last_name and instance.last_name != empleado.apellido:
            empleado.apellido = instance.last_name
            cambios = True

        if cambios:
            empleado.save(update_fields=["email", "nombre", "apellido"])
            print(f"♻️ Empleado sincronizado con el usuario: {instance.username}")

    except Empleado.DoesNotExist:
        # No creamos automáticamente el empleado
        print(f"ℹ️ Usuario '{instance.username}' no tiene Empleado asociado (se creará manualmente desde el sistema).")
