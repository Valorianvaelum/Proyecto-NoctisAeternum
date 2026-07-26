"""
Django settings for NoctisProyecto project.
Configuración principal del sistema Noctis Aeternum.
"""

from pathlib import Path
import os
import datetime
from django.core.exceptions import ImproperlyConfigured

# ------------------------
# Rutas principales
# ------------------------
BASE_DIR = Path(__file__).resolve().parent.parent

# ------------------------
# Entorno y seguridad
# ------------------------
ENVIRONMENT = os.getenv("DJANGO_ENV", "development")

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("SECRET_KEY debe configurarse mediante una variable de entorno.")
DEBUG = ENVIRONMENT != "production"  # Automático según entorno
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if host.strip()
]

if ENVIRONMENT == "production" and SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("SECRET_KEY debe configurarse de forma segura en producción.")

# ------------------------
# Aplicaciones instaladas
# ------------------------
INSTALLED_APPS = [
    "NoctisApp",                 # Aplicación principal
    "django.contrib.humanize",   # Formateo de números, fechas, etc.
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

# ------------------------
# Middleware
# ------------------------
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# ------------------------
# Login / Logout
# ------------------------
LOGIN_URL = "/accounts/login/"
LOGOUT_REDIRECT_URL = "/accounts/login/"   # después de cerrar sesión, redirige al login
LOGIN_REDIRECT_URL = "/"                   # después de iniciar sesión, redirige al inicio

# ------------------------
# URL principal
# ------------------------
ROOT_URLCONF = "NoctisProyecto.urls"

# ------------------------
# Templates
# ------------------------
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",

                # ✅ Contexto global personalizado (año actual)
                "NoctisApp.context_processors.year_context",
                'NoctisApp.context_processors.user_role_context',
            ],
        },
    },
]

WSGI_APPLICATION = "NoctisProyecto.wsgi.application"

# ------------------------
# Base de datos (MySQL)
# ------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.getenv("DB_NAME"),
        "USER": os.getenv("DB_USER"),
        "PASSWORD": os.getenv("DB_PASSWORD"),
        "HOST": os.getenv("DB_HOST"),
        "PORT": os.getenv("DB_PORT"),
        "OPTIONS": {
            "charset": "utf8mb4",
            "init_command": "SET sql_mode='STRICT_ALL_TABLES'",
        },
    }
}

# ------------------------
# Validación de contraseñas
# ------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ------------------------
# Idioma y zona horaria
# ------------------------
LANGUAGE_CODE = "es-ar"
TIME_ZONE = "America/Argentina/Buenos_Aires"
USE_I18N = True
USE_TZ = True

# ------------------------
# Archivos estáticos
# ------------------------
STATIC_URL = "static/"

# ✅ Preparado para producción
STATIC_ROOT = BASE_DIR / "staticfiles"

# ------------------------
# Archivos multimedia (opcional)
# ------------------------
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# ------------------------
# Primary key por defecto
# ------------------------
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

# ------------------------
# Seguridad adicional (comentado hasta producción)
# ------------------------
SECURE_HSTS_SECONDS = 31536000 if ENVIRONMENT == "production" else 0
SECURE_SSL_REDIRECT = ENVIRONMENT == "production"
SESSION_COOKIE_SECURE = ENVIRONMENT == "production"
CSRF_COOKIE_SECURE = ENVIRONMENT == "production"

# ------------------------
# Información adicional del proyecto
# ------------------------
PROJECT_NAME = "Noctis Aeternum"
PROJECT_YEAR = datetime.datetime.now().year
