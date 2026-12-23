from django.conf import settings
from django.db import models


class RegistroAuditoria(models.Model):
    """Bitácora de operaciones críticas (RN-14, RN-20). Solo admite altas."""

    class Resultado(models.TextChoices):
        EXITO = "exito", "Éxito"
        RECHAZO = "rechazo", "Rechazo"

    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # Conserva quién actuó aunque no haya cuenta: «Invitado» o el servicio automático.
    actor = models.CharField(max_length=150)
    accion = models.CharField("acción", max_length=60, db_index=True)
    objeto = models.CharField(max_length=120, blank=True, db_index=True)
    resultado = models.CharField(max_length=10, choices=Resultado, default=Resultado.EXITO)
    detalle = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)

    class Meta:
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"
        ordering = ["-fecha", "-id"]
        default_permissions = ("view",)

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} {self.accion}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise TypeError("Los registros de auditoría no se modifican.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Los registros de auditoría no se eliminan.")
