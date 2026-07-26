from django.core.exceptions import ValidationError
from django.db import transaction

from NoctisApp.models import OrdenTrabajo, SolicitudServicio


@transaction.atomic
def convertir_solicitud_en_ot(solicitud):
    solicitud = (
        SolicitudServicio.objects.select_for_update()
        .select_related("cliente", "dispositivo", "servicio", "empleado_asignado")
        .get(pk=solicitud.pk)
    )
    existente = OrdenTrabajo.objects.filter(solicitud_origen=solicitud).first()
    if existente:
        return existente, False
    if solicitud.estado in {"Finalizado", "Cancelado"}:
        raise ValidationError("Una solicitud finalizada o cancelada no puede convertirse en OT.")
    if not solicitud.dispositivo:
        raise ValidationError("Asigne un dispositivo antes de generar la OT.")
    if not solicitud.empleado_asignado:
        raise ValidationError("Asigne un empleado responsable antes de generar la OT.")

    orden = OrdenTrabajo.objects.create(
        id_cliente=solicitud.cliente,
        id_dispositivo=solicitud.dispositivo,
        id_empleado=solicitud.empleado_asignado,
        solicitud_origen=solicitud,
        estado="Pendiente",
        diagnostico=f"{solicitud.servicio.nombre}: pendiente de diagnóstico",
        observaciones=solicitud.observaciones,
        costo_estimado=solicitud.servicio.precio_base,
    )
    solicitud.estado = "En proceso"
    solicitud.save(update_fields=["estado", "ultima_modificacion"])
    return orden, True
