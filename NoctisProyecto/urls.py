from django.contrib import admin
from django.urls import path, include
from django.shortcuts import redirect

urlpatterns = [
    # ==========================
    # 🌐 Redirección raíz → Dashboard principal
    # ==========================
    path("", lambda request: redirect("noctis:dashboard")),

    # ==========================
    # 🧭 Rutas principales del sistema
    # ==========================
    path("", include(("NoctisApp.urls", "noctis"), namespace="noctis")),

    # ==========================
    # 🛠️ Panel administrativo nativo de Django
    # ==========================
    path("admin/", admin.site.urls),

    # ==========================
    # 🔐 Autenticación (Login, Logout, Password Reset)
    # ==========================
    path("accounts/", include("django.contrib.auth.urls")),
]
