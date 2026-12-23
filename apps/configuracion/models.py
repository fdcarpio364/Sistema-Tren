from django.db import models


class Parametro(models.Model):
    """Políticas del servicio que el administrador puede cambiar sin tocar el código (RU-29)."""

    MINUTOS_RESERVA = "minutos_reserva"
    MAX_PASAJEROS = "max_pasajeros_reserva"

    PREDETERMINADOS = {
        MINUTOS_RESERVA: (15, "Minutos que se retienen los cupos mientras se completa el pago"),
        MAX_PASAJEROS: (8, "Cantidad máxima de pasajeros por reserva"),
    }

    clave = models.CharField(max_length=50, primary_key=True)
    valor = models.PositiveIntegerField()

    class Meta:
        verbose_name = "parámetro"
        verbose_name_plural = "parámetros"
        default_permissions = ("change",)

    def __str__(self):
        return f"{self.clave} = {self.valor}"

    @classmethod
    def obtener(cls, clave):
        valor = cls.objects.filter(pk=clave).values_list("valor", flat=True).first()
        return cls.PREDETERMINADOS[clave][0] if valor is None else valor
