# ==========================
# Context Processors personalizados - Noctis Aeternum
# ==========================
import datetime
from django.contrib.auth.models import Group
from NoctisApp.models import Empleado

def year_context(request):
    """
    Inyecta automáticamente el año actual en todas las plantillas.
    Permite usar {{ year }} globalmente.
    """
    return {"year": datetime.datetime.now().year}


def user_role_context(request):
    """
    Contexto global: agrega el rol del empleado logueado a todas las plantillas.
    """
    rol = None
    if request.user.is_authenticated:
        try:
            rol = request.user.empleado.rol
        except Empleado.DoesNotExist:
            pass

    return {"rol_usuario": rol}