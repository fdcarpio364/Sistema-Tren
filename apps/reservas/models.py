import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.crypto import get_random_string

from apps.configuracion.cifrado import TextoCifradoField
from apps.viajes.models import TipoPasajero, Viaje

# Sin 0/O ni 1/I/L para que se pueda dictar y escribir sin confusiones.
ALFABETO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


def generar_codigo():
    return get_random_string(8, ALFABETO)


class Reserva(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente de pago"
        PAGADA = "pagada", "Pagada"
        VENCIDA = "vencida", "Vencida"
        CANCELADA = "cancelada", "Cancelada"

    class Canal(models.TextChoices):
        WEB = "web", "Web"
        BOLETERIA = "boleteria", "Boletería"

    codigo = models.CharField(max_length=8, unique=True, default=generar_codigo, editable=False)
    # Identificador secreto del enlace; permite comprar como invitado sin crear una cuenta.
    token = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    viaje = models.ForeignKey(Viaje, on_delete=models.PROTECT, related_name="reservas")
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reservas",
    )
    operador = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    canal = models.CharField(max_length=10, choices=Canal, default=Canal.WEB)
    contacto_nombre = models.CharField(max_length=150)
    contacto_email = models.EmailField()
    contacto_telefono = TextoCifradoField(blank=True)
    estado = models.CharField(max_length=10, choices=Estado, default=Estado.PENDIENTE)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    creada_en = models.DateTimeField(auto_now_add=True)
    vence_en = models.DateTimeField()

    class Meta:
        ordering = ["-creada_en"]
        default_permissions = ()
        permissions = [("vender_boleteria", "Puede reservar y cobrar en boletería")]
        indexes = [models.Index(fields=["viaje", "estado", "vence_en"])]

    def __str__(self):
        return self.codigo

    @property
    def vigente(self):
        return self.estado == self.Estado.PENDIENTE and self.vence_en > timezone.now()

    @property
    def segundos_restantes(self):
        return max(0, int((self.vence_en - timezone.now()).total_seconds()))

    @property
    def estado_visible(self):
        """Muestra «Vencida» aunque la tarea programada todavía no la haya marcado."""
        if self.estado == self.Estado.PENDIENTE and not self.vigente:
            return self.Estado.VENCIDA
        return self.Estado(self.estado)


class Pasajero(models.Model):
    class Documento(models.TextChoices):
        CEDULA = "cedula", "Cédula"
        PASAPORTE = "pasaporte", "Pasaporte"

    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE, related_name="pasajeros")
    nombre_completo = models.CharField(max_length=150)
    tipo_documento = models.CharField(max_length=10, choices=Documento)
    documento = TextoCifradoField()
    tipo = models.CharField(max_length=15, choices=TipoPasajero)
    procedencia = models.CharField(max_length=80)
    # Se guarda el valor cobrado: un cambio posterior de tarifa no altera esta compra.
    tarifa_aplicada = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["id"]
        default_permissions = ()

    def __str__(self):
        return self.nombre_completo

    @property
    def documento_oculto(self):
        return f"•••{self.documento[-4:]}"
