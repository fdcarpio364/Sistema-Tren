import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.reservas.services import vencer_reservas


class Command(BaseCommand):
    help = "Marca como vencidas las reservas sin pagar."

    def add_arguments(self, parser):
        parser.add_argument("--cada", type=int, metavar="SEGUNDOS", help="Repite sin detenerse.")

    def handle(self, *args, cada=None, **options):
        while True:
            close_old_connections()
            self.stdout.write(f"Reservas vencidas: {vencer_reservas()}")
            if not cada:
                break
            time.sleep(cada)
