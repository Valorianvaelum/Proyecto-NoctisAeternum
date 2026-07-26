# ===========================================
# estado_sistema_views.py — versión optimizada y robusta
# ===========================================

from django.shortcuts import render
from django.http import JsonResponse
from django.db import connection
from django.apps import apps
from django.conf import settings
from django.contrib.auth.decorators import login_required
import django, platform, socket, psutil, datetime


@login_required
def estado_sistema(request):
    """Vista de diagnóstico avanzada del sistema Noctis Aeternum."""
    # ==========================
    # Verificación de Base de Datos
    # ==========================
    try:
        start = datetime.datetime.now()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
        latency = (datetime.datetime.now() - start).total_seconds() * 1000
        db_status = True
    except Exception as e:
        print("⚠️ [Noctis Estado del Sistema] Error al conectar con la base de datos:", e)
        db_status = False
        latency = None

    # ==========================
    # Información del Servidor
    # ==========================
    hostname = platform.node()
    try:
        ip_address = socket.gethostbyname(hostname)
    except Exception:
        ip_address = "No disponible"

    cpu_percent = round(psutil.cpu_percent(interval=1), 1)
    ram_percent = round(psutil.virtual_memory().percent, 1)
    uptime_seconds = datetime.datetime.now() - datetime.datetime.fromtimestamp(psutil.boot_time())
    uptime = str(uptime_seconds).split('.')[0]
    disk = psutil.disk_usage('/')
    disk_percent = round(disk.percent, 1)
    total_disk_gb = round(disk.total / (1024 ** 3), 1)
    free_disk_gb = round(disk.free / (1024 ** 3), 1)

    # ==========================
    # Conteo de registros por modelo
    # ==========================
    conteos = {}
    modelos = [
        ("Clientes", "Cliente"),
        ("Empleados", "Empleado"),
        ("Órdenes", "OrdenTrabajo"),
        ("Facturas", "Factura"),
        ("Insumos", "Insumo"),
    ]
    for nombre, modelo in modelos:
        try:
            ModelClass = apps.get_model("NoctisApp", modelo)
            conteos[nombre] = ModelClass.objects.count()
        except Exception:
            conteos[nombre] = "—"

    # ==========================
    # Contexto para el template
    # ==========================
    contexto = {
        "django_version": django.get_version(),
        "python_version": platform.python_version(),
        "debug_mode": settings.DEBUG,
        "hostname": hostname,
        "ip_address": ip_address,
        "cpu_percent": cpu_percent,
        "ram_percent": ram_percent,
        "disk_percent": disk_percent,
        "total_disk_gb": total_disk_gb,
        "free_disk_gb": free_disk_gb,
        "uptime": uptime,
        "db_status": db_status,
        "latency": round(latency, 2) if latency else None,
        "conteos": conteos,
        "django_status": True,  # Django activo
    }

    return render(request, "estado_sistema.html", contexto)


@login_required
def estado_sistema_datos(request):
    """Devuelve métricas del sistema en formato JSON para monitoreo en tiempo real (AJAX)."""
    cpu = round(psutil.cpu_percent(interval=0.5), 1)
    ram = round(psutil.virtual_memory().percent, 1)
    disk = psutil.disk_usage('/')
    free_disk_gb = round(disk.free / (1024 ** 3), 1)
    total_disk_gb = round(disk.total / (1024 ** 3), 1)

    try:
        start = datetime.datetime.now()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
        latency = (datetime.datetime.now() - start).total_seconds() * 1000
        db_status = True
    except Exception:
        latency = None
        db_status = False

    data = {
        "cpu": cpu,
        "ram": ram,
        "disk": round(disk.percent, 1),
        "free_disk_gb": free_disk_gb,
        "total_disk_gb": total_disk_gb,
        "db_status": db_status,
        "latency": round(latency, 2) if latency else None,
    }
    return JsonResponse(data)
