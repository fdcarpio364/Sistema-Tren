from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Count, F, Q
from django.utils import timezone


class TipoPasajero(models.TextChoices):
    NACIONAL = "nacional", "Nacional"
    EXTRANJERO = "extranjero", "Extranjero"
    NINO = "nino", "Niño o niña"
    ADULTO_MAYOR = "adulto_mayor", "Adulto mayor"


class Estacion(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    ciudad = models.CharField(max_length=80)

    class Meta:
        verbose_name = "estación"
        verbose_name_plural = "estaciones"
        ordering = ["nombre"]
        default_permissions = ()

    def __str__(self):
        return self.nombre


class Ruta(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    origen = models.ForeignKey(Estacion, on_delete=models.PROTECT, related_name="rutas_origen")
    destino = models.ForeignKey(Estacion, on_delete=models.PROTECT, related_name="rutas_destino")
    descripcion = models.TextField("descripción", blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        default_permissions = ()
        constraints = [
            models.CheckConstraint(
                condition=~Q(origen=F("destino")),
                name="ruta_origen_distinto_destino",
                violation_error_message="El origen y el destino deben ser estaciones distintas.",
            )
        ]

    def __str__(self):
        return self.nombre


class Tarifa(models.Model):
    """Precio por tipo de pasajero y período de vigencia (RN-09, RN-10)."""

    ruta = models.ForeignKey(Ruta, on_delete=models.PROTECT, related_name="tarifas")
    tipo_pasajero = models.CharField(max_length=15, choices=TipoPasajero)
    valor = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField(null=True, blank=True, help_text="Vacío: sin fecha de fin.")

    class Meta:
        ordering = ["ruta", "tipo_pasajero", "-vigente_desde"]
        default_permissions = ()

    def __str__(self):
        return f"{self.get_tipo_pasajero_display()} ${self.valor}"

    def clean(self):
        if not self.vigente_desde or not self.ruta_id:
            return
        if self.vigente_hasta and self.vigente_hasta < self.vigente_desde:
            raise ValidationError({"vigente_hasta": "Debe ser posterior al inicio de vigencia."})
        otras = Tarifa.objects.filter(ruta=self.ruta_id, tipo_pasajero=self.tipo_pasajero)
        otras = otras.exclude(pk=self.pk).filter(
            Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gte=self.vigente_desde)
        )
        if self.vigente_hasta:
            otras = otras.filter(vigente_desde__lte=self.vigente_hasta)
        if otras.exists():
            raise ValidationError(
                "Ya hay una tarifa para ese tipo de pasajero en esas fechas. "
                "Ponle fecha de fin antes de crear la nueva."
            )


def cupo_ocupado(prefijo=""):
    """Condición de una reserva que ocupa lugar: pagada, o pendiente y aún vigente."""
    return Q(**{f"{prefijo}estado": "pagada"}) | Q(
        **{f"{prefijo}estado": "pendiente", f"{prefijo}vence_en__gt": timezone.now()}
    )


class ViajeQuerySet(models.QuerySet):
    def con_cupos(self):
        return self.annotate(
            ocupados=Count("reservas__pasajeros", filter=cupo_ocupado("reservas__"), distinct=True)
        ).annotate(disponibles=F("capacidad") - F("ocupados"))

    def en_venta(self):
        return self.filter(estado__in=Viaje.ESTADOS_EN_VENTA, salida__gt=timezone.now())


class Viaje(models.Model):
    """Una salida concreta: ruta, fecha, hora y capacidad."""

    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        PROGRAMADO = "programado", "Programado"
        RETRASADO = "retrasado", "Retrasado"
        EN_CURSO = "en_curso", "En curso"
        FINALIZADO = "finalizado", "Finalizado"
        CANCELADO = "cancelado", "Cancelado"

    ESTADOS_EN_VENTA = (Estado.PROGRAMADO, Estado.RETRASADO)
    ESTADOS_ABORDAJE = (Estado.PROGRAMADO, Estado.RETRASADO, Estado.EN_CURSO)

    ruta = models.ForeignKey(Ruta, on_delete=models.PROTECT, related_name="viajes")
    salida = models.DateTimeField("salida", db_index=True)
    capacidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    estado = models.CharField(max_length=12, choices=Estado, default=Estado.BORRADOR)

    objects = ViajeQuerySet.as_manager()

    class Meta:
        ordering = ["salida"]
        default_permissions = ()
        permissions = [
            ("gestionar_oferta", "Puede configurar rutas, viajes y tarifas"),
            ("operar_viaje", "Puede consultar la operación del viaje"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["ruta", "salida"],
                name="viaje_ruta_salida_unica",
                violation_error_message="Ya existe un viaje de esa ruta con la misma salida.",
            ),
            models.CheckConstraint(condition=Q(capacidad__gte=1), name="viaje_capacidad_positiva"),
        ]

    def __str__(self):
        return f"{self.ruta} · {timezone.localtime(self.salida):%d/%m/%Y %H:%M}"

    @property
    def a_la_venta(self):
        return self.estado in self.ESTADOS_EN_VENTA and self.salida > timezone.now()

    @property
    def fecha_local(self):
        return timezone.localtime(self.salida).date()

    def contar_ocupados(self):
        return self.reservas.filter(cupo_ocupado()).aggregate(n=Count("pasajeros"))["n"]

    def contar_disponibles(self):
        return self.capacidad - self.contar_ocupados()

    def tarifas_vigentes(self):
        """Devuelve {tipo_pasajero: valor} para la fecha del viaje."""
        fecha = self.fecha_local
        tarifas = self.ruta.tarifas.filter(vigente_desde__lte=fecha).filter(
            Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gte=fecha)
        )
        return {t.tipo_pasajero: t.valor for t in tarifas}
