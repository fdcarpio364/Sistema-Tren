import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.reservas.models import Reserva


class Pago(models.Model):
    """Un intento de cobro. No guarda datos de tarjetas: esos quedan en la pasarela."""

    class Metodo(models.TextChoices):
        TARJETA = "tarjeta", "Tarjeta"
        EFECTIVO = "efectivo", "Efectivo"

    class Estado(models.TextChoices):
        INICIADO = "iniciado", "Iniciado"
        APROBADO = "aprobado", "Aprobado"
        RECHAZADO = "rechazado", "Rechazado"
        POR_DEVOLVER = "por_devolver", "Por devolver"

    reserva = models.ForeignKey(Reserva, on_delete=models.PROTECT, related_name="pagos")
    referencia = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    metodo = models.CharField("método", max_length=10, choices=Metodo)
    monto = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=12, choices=Estado, default=Estado.INICIADO)
    transaccion_externa = models.CharField(max_length=100, null=True, blank=True, unique=True)
    motivo = models.CharField(max_length=200, blank=True)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    iniciado_en = models.DateTimeField(auto_now_add=True)
    procesado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-iniciado_en"]
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=["reserva"], condition=Q(estado="aprobado"), name="pago_un_aprobado_por_reserva"
            )
        ]

    def __str__(self):
        return f"{self.reserva} · {self.get_estado_display()} · ${self.monto}"
