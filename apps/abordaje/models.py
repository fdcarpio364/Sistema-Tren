from django.conf import settings
from django.db import models

from apps.boletos.models import Boleto
from apps.viajes.models import Viaje


class Abordaje(models.Model):
    # OneToOne: la base de datos misma impide abordar dos veces con un boleto (RN-05).
    boleto = models.OneToOneField(Boleto, on_delete=models.PROTECT, related_name="abordaje")
    viaje = models.ForeignKey(Viaje, on_delete=models.PROTECT, related_name="abordajes")
    validador = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="abordajes_registrados"
    )
    fecha_hora = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_hora"]
        default_permissions = ()
        permissions = [("validar_boleto", "Puede validar boletos y registrar abordajes")]

    def __str__(self):
        return f"{self.boleto} · {self.fecha_hora:%d/%m/%Y %H:%M}"
