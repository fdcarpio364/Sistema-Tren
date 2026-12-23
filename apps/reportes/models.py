from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.viajes.models import Ruta


class Reporte(models.Model):
    """Reporte generado: guarda quién lo pidió y con qué filtros (RF-009).

    Los indicadores no se guardan: se calculan con los boletos y viajes registrados
    (ver indicadores.py), para que nunca contradigan a los datos de origen.
    """

    class Formato(models.TextChoices):
        PDF = "pdf", "PDF"
        EXCEL = "xlsx", "Excel"
        XML = "xml", "XML"

    fecha_inicio = models.DateField()
    fecha_fin = models.DateField()
    ruta = models.ForeignKey(Ruta, null=True, blank=True, on_delete=models.PROTECT)
    formato = models.CharField(max_length=4, choices=Formato)
    generado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reportes"
    )
    fecha_generacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_generacion", "-id"]
        default_permissions = ()
        permissions = [("consultar_indicadores", "Puede consultar indicadores y generar reportes")]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_fin__gte=F("fecha_inicio")), name="reporte_periodo_valido"
            )
        ]

    def __str__(self):
        return f"{self.fecha_inicio:%d/%m/%Y} a {self.fecha_fin:%d/%m/%Y} ({self.get_formato_display()})"
