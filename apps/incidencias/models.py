from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.boletos.models import Boleto
from apps.viajes.models import Viaje


class Incidencia(models.Model):
    """Novedad de un viaje, asociada si corresponde a un boleto (RF-008_04, RN-18)."""

    class Tipo(models.TextChoices):
        NOVEDAD = "novedad", "Novedad"
        RETRASO = "retraso", "Retraso"
        CANCELACION = "cancelacion", "Cancelación del viaje"
        TECNICA = "tecnica", "Falla técnica"
        ABORDAJE = "abordaje", "Problema en el abordaje"

    class Estado(models.TextChoices):
        ABIERTA = "abierta", "Abierta"
        EN_ATENCION = "en_atencion", "En atención"
        RESUELTA = "resuelta", "Resuelta"

    viaje = models.ForeignKey(Viaje, on_delete=models.PROTECT, related_name="incidencias")
    boleto = models.ForeignKey(
        Boleto, null=True, blank=True, on_delete=models.PROTECT, related_name="incidencias"
    )
    tipo = models.CharField(max_length=12, choices=Tipo)
    descripcion = models.TextField("descripción", max_length=1000)
    minutos_retraso = models.PositiveSmallIntegerField(null=True, blank=True)
    estado = models.CharField(max_length=12, choices=Estado, default=Estado.ABIERTA)
    reportada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="incidencias_reportadas"
    )
    fecha_hora = models.DateTimeField(auto_now_add=True)
    atendida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    resultado = models.TextField("resultado de la atención", max_length=1000, blank=True)
    resuelta_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha_hora", "-id"]
        default_permissions = ()
        permissions = [
            ("reportar_incidencia", "Puede reportar y consultar incidencias"),
            ("atender_incidencia", "Puede atender y resolver incidencias"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(tipo="retraso") | Q(minutos_retraso__gt=0),
                name="incidencia_retraso_con_minutos",
                violation_error_message="Indica los minutos de retraso.",
            )
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.viaje}"
