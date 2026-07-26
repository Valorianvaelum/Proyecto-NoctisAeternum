from django.apps import AppConfig


class NoctisappConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'NoctisApp'
    verbose_name = "Noctis"

    def ready(self):
        import NoctisApp.signals  # ✅ registra las señales al iniciar el servidor