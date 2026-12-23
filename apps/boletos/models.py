import uuid

from django.db import models
from django.db.models import Q

from apps.reservas.models import Pasajero, generar_codigo
from apps.viajes.models import Viaje


class Boleto(models.Model):
    """Boleto de un pasajero. Solo existe después de un pago aprobado.

    Los estados «reservado» y «pagado» del caso corresponden a la etapa anterior y se
    llevan en Reserva; aquí empieza el ciclo: emitido → utilizado o cancelado.
    """

    class Estado(models.TextChoices):
        EMITIDO = "emitido", "Emitido"
        UTILIZADO = "utilizado", "Utilizado"
        CANCELADO = "cancelado", "Cancelado"

    codigo = models.UUIDField(unique=True, default=uuid.uuid4, editable=False)
    # Alternativa corta para escribirla a mano si la cámara no lee el QR.
    codigo_manual = models.CharField(
        max_length=8, unique=True, default=generar_codigo, editable=False
    )
    pasajero = models.ForeignKey(Pasajero, on_delete=models.PROTECT, related_name="boletos")
    viaje = models.ForeignKey(Viaje, on_delete=models.PROTECT, related_name="boletos")
    precio = models.DecimalField(max_digits=8, decimal_places=2)
    estado = models.CharField(max_length=10, choices=Estado, default=Estado.EMITIDO)
    emitido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-emitido_en", "-id"]
        default_permissions = ("view",)
        constraints = [
            models.UniqueConstraint(
                fields=["pasajero"],
                condition=~Q(estado="cancelado"),
                name="boleto_uno_vigente_por_pasajero",
            )
        ]

    def __str__(self):
        return self.codigo_manual

    @property
    def codigo_legible(self):
        return f"{self.codigo_manual[:4]}-{self.codigo_manual[4:]}"
