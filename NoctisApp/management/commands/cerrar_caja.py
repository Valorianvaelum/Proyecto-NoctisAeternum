from django.core.management.base import BaseCommand
from NoctisApp.services.finanzas import cerrar_caja_automatica

class Command(BaseCommand):
    help = "Cierra automáticamente la caja activa al final del día."

    def handle(self, *args, **options):
        cerrar_caja_automatica()
        self.stdout.write(self.style.SUCCESS("✅ Cierre de caja completado."))
