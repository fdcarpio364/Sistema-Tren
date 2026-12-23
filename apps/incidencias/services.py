from django.db import transaction
from django.utils import timezone

from apps.auditoria.services import registrar
from apps.viajes.models import Viaje

from .models import Incidencia


class IncidenciaError(Exception):
    """El mensaje se puede mostrar al usuario."""


# Un viaje solo avanza en este orden; el retraso y la cancelación entran por incidencia.
SIGUIENTE_ESTADO = {
    Viaje.Estado.PROGRAMADO: Viaje.Estado.EN_CURSO,
    Viaje.Estado.RETRASADO: Viaje.Estado.EN_CURSO,
    Viaje.Estado.EN_CURSO: Viaje.Estado.FINALIZADO,
}


@transaction.atomic
def reportar(incidencia, usuario):
    """Guarda la incidencia y, si es retraso o cancelación, actualiza el viaje."""
    viaje = Viaje.objects.select_for_update().get(pk=incidencia.viaje_id)
    nuevo = None
    if incidencia.tipo in (Incidencia.Tipo.RETRASO, Incidencia.Tipo.CANCELACION):
        if viaje.estado not in Viaje.ESTADOS_EN_VENTA:
            raise IncidenciaError(
                f"No se puede: el viaje está {viaje.get_estado_display().lower()}."
            )
        es_retraso = incidencia.tipo == Incidencia.Tipo.RETRASO
        nuevo = Viaje.Estado.RETRASADO if es_retraso else Viaje.Estado.CANCELADO
    incidencia.reportada_por = usuario
    incidencia.save()
    registrar(
        "incidencia.reportar", f"incidencia {incidencia.pk}", viaje=viaje.pk, tipo=incidencia.tipo
    )
    if nuevo:
        _cambiar_estado(viaje, nuevo)
    return incidencia


@transaction.atomic
def avanzar_viaje(viaje_id):
    viaje = Viaje.objects.select_for_update().get(pk=viaje_id)
    nuevo = SIGUIENTE_ESTADO.get(viaje.estado)
    if nuevo is None:
        raise IncidenciaError(f"El viaje está {viaje.get_estado_display().lower()}.")
    _cambiar_estado(viaje, nuevo)
    return viaje


@transaction.atomic
def atender(incidencia_id, usuario, resultado=""):
    """Sin resultado, la toma en atención; con resultado, la resuelve."""
    incidencia = Incidencia.objects.select_for_update().get(pk=incidencia_id)
    if incidencia.estado == Incidencia.Estado.RESUELTA:
        raise IncidenciaError("La incidencia ya estaba resuelta.")
    incidencia.atendida_por = usuario
    if resultado:
        incidencia.estado = Incidencia.Estado.RESUELTA
        incidencia.resultado = resultado
        incidencia.resuelta_en = timezone.now()
    else:
        incidencia.estado = Incidencia.Estado.EN_ATENCION
    incidencia.save()
    registrar("incidencia.atender", f"incidencia {incidencia.pk}", estado=incidencia.estado)
    return incidencia


def _cambiar_estado(viaje, nuevo):
    anterior, viaje.estado = viaje.estado, nuevo
    viaje.save(update_fields=["estado"])
    registrar("viaje.cambiar_estado", f"viaje {viaje.pk}", anterior=anterior, nuevo=nuevo)
