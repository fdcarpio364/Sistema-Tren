from datetime import datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string

from apps.usuarios import roles
from apps.usuarios.models import Usuario
from apps.viajes.models import Estacion, Ruta, Tarifa, TipoPasajero, Viaje

CUENTAS = [
    ("admin@tren.test", "Andrea Administradora", roles.ADMINISTRADOR),
    ("boleteria@tren.test", "Bruno Boletería", roles.BOLETERIA),
    ("control@tren.test", "Carla Control", roles.CONTROL),
    ("operador@tren.test", "Óscar Operador", roles.FERROVIARIO),
    ("seguridad@tren.test", "Sara Seguridad", roles.SEGURIDAD),
    ("soporte@tren.test", "Samuel Soporte", roles.SOPORTE),
    ("gestor@tren.test", "Gabriela Gestora", roles.INSTITUCIONAL),
    ("turista@tren.test", "Tomás Turista", roles.TURISTA),
]


class Command(BaseCommand):
    help = "Crea los roles y, con --demo, cuentas, ruta, tarifas y viajes de prueba."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true")
        parser.add_argument(
            "--restablecer-permisos",
            action="store_true",
            help="Devuelve a cada rol sus permisos originales. Úsalo al actualizar de versión.",
        )
        parser.add_argument("--clave", help="Contraseña de las cuentas de prueba.")

    @transaction.atomic
    def handle(self, *args, demo=False, clave=None, restablecer_permisos=False, **options):
        roles.crear_roles(restablecer=restablecer_permisos)
        self.stdout.write("Roles listos.")
        if demo:
            if not settings.DEBUG:
                raise CommandError("Los datos de prueba solo se cargan en desarrollo.")
            self._cuentas(clave)
            self._oferta()

    def _cuentas(self, clave):
        generada = not clave
        clave = clave or f"Tren-{get_random_string(8)}7"
        try:
            validate_password(clave)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from None
        nuevas = 0
        for correo, nombre, rol in CUENTAS:
            if not Usuario.objects.filter(email=correo).exists():
                usuario = Usuario.objects.create_user(correo, clave, nombre_completo=nombre)
                usuario.groups.add(Group.objects.get(name=rol))
                nuevas += 1
        self.stdout.write(f"Cuentas de prueba nuevas: {nuevas}")
        if nuevas and generada:
            self.stdout.write(self.style.WARNING(f"Contraseña de las cuentas nuevas: {clave}"))

    def _oferta(self):
        ibarra, _ = Estacion.objects.get_or_create(
            nombre="Estación de Ibarra", defaults={"ciudad": "Ibarra"}
        )
        salinas, _ = Estacion.objects.get_or_create(
            nombre="Estación de Salinas", defaults={"ciudad": "Salinas"}
        )
        ruta, _ = Ruta.objects.get_or_create(
            nombre="Ibarra–Salinas",
            defaults={"origen": ibarra, "destino": salinas, "descripcion": "Ida y vuelta en el día."},
        )
        hoy = timezone.localdate()
        # 20 y 40 son las tarifas citadas en el caso; las especiales son valores de ejemplo.
        for tipo, valor in {
            TipoPasajero.NACIONAL: 20,
            TipoPasajero.EXTRANJERO: 40,
            TipoPasajero.NINO: 10,
            TipoPasajero.ADULTO_MAYOR: 10,
        }.items():
            if not ruta.tarifas.filter(tipo_pasajero=tipo).exists():
                Tarifa.objects.create(ruta=ruta, tipo_pasajero=tipo, valor=valor, vigente_desde=hoy)

        # Un viaje de hoy para probar el abordaje y salidas de jueves a domingo.
        ahora = timezone.localtime().replace(second=0, microsecond=0)
        hoy_mas_tarde = ahora + timedelta(hours=3)
        if hoy_mas_tarde.date() != hoy:
            hoy_mas_tarde = ahora.replace(hour=23, minute=59)
        if not Viaje.objects.filter(salida__date=hoy).exists():
            Viaje.objects.create(ruta=ruta, salida=hoy_mas_tarde, capacidad=100, estado="programado")
        for dias in range(1, 15):
            fecha = hoy + timedelta(days=dias)
            if fecha.weekday() in (3, 4, 5, 6):
                salida = timezone.make_aware(datetime.combine(fecha, time(10, 30)))
                Viaje.objects.get_or_create(
                    ruta=ruta, salida=salida, defaults={"capacidad": 100, "estado": "programado"}
                )
        self.stdout.write("Ruta, tarifas y viajes de prueba listos.")
