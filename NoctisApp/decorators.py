from django.core.exceptions import PermissionDenied
from django.contrib.auth.views import redirect_to_login
from functools import wraps

def role_required(*roles_permitidos):
    """
    Decorador que restringe acceso según el rol del empleado.
    Permite el acceso a superusuarios y staff por defecto.
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            # 🔹 Si no está autenticado, no puede acceder
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())

            # 🔹 Superusuario y staff siempre pueden entrar
            if request.user.is_superuser or request.user.is_staff:
                return view_func(request, *args, **kwargs)

            # 🔹 Si tiene relación con Empleado, validar su rol
            empleado = getattr(request.user, "empleado", None)
            if not empleado:
                raise PermissionDenied("No tiene un perfil de empleado asociado.")

            if empleado.rol not in roles_permitidos:
                raise PermissionDenied("No tiene permisos para acceder a esta sección.")

            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator
