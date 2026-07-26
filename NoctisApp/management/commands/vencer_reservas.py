from django.core.management.base import BaseCommand

from NoctisApp.services.reservas import vencer_reservas


class Command(BaseCommand):
    help = "Marca como vencidas las reservas activas cuya fecha límite ya pasó."

    def handle(self, *args, **options):
        reservas_vencidas, senas_pendientes = vencer_reservas()
        self.stdout.write(
            self.style.SUCCESS(
                "Reservas vencidas: "
                f"{reservas_vencidas}. "
                f"Señas pendientes de resolución: {senas_pendientes}."
            )
        )
