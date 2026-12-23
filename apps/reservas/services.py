"""Reglas de negocio de las reservas.

Orden de bloqueo en todo el sistema: Viaje → Reserva → Pago → Boleto. Respetarlo
evita que dos operaciones se bloqueen entre sí.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.auditoria.services import registrar
from apps.configuracion.models import Parametro
from apps.viajes.models import Viaje

from .models import Pasajero, Reserva


class ReservaError(Exception):
    """El mensaje se puede mostrar al usuario."""


@transaction.atomic
def crear_reserva(*, viaje_id, pasajeros, contacto, usuario=None, operador=None):
    """Retiene los cupos solo si alcanzan (RN-01, RN-02, RN-08).

    `select_for_update` bloquea la fila del viaje: dos compradores del último cupo
    pasan de uno en uno y el segundo ya ve el cupo ocupado (RF-004_03).
    """
    viaje = Viaje.objects.select_for_update().select_related(None).get(pk=viaje_id)
    if not viaje.a_la_venta:
        raise ReservaError("Este viaje ya no está a la venta.")
    maximo = Parametro.obtener(Parametro.MAX_PASAJEROS)
    if not 1 <= len(pasajeros) <= maximo:
        raise ReservaError(f"Puedes reservar entre 1 y {maximo} pasajeros.")
    disponibles = viaje.contar_disponibles()
    if len(pasajeros) > disponibles:
        raise ReservaError(
            "Los cupos de este viaje se agotaron."
            if disponibles <= 0
            else f"Solo quedan {disponibles} cupos en este viaje."
        )

    tarifas = viaje.tarifas_vigentes()
    try:
        valores = [tarifas[p["tipo"]] for p in pasajeros]
    except KeyError:
        raise ReservaError("No hay una tarifa vigente para uno de los pasajeros.") from None

    reserva = Reserva.objects.create(
        viaje=viaje,
        usuario=usuario,
        operador=operador,
        canal=Reserva.Canal.BOLETERIA if operador else Reserva.Canal.WEB,
        total=sum(valores),
        vence_en=timezone.now() + timedelta(minutes=Parametro.obtener(Parametro.MINUTOS_RESERVA)),
        **contacto,
    )
    Pasajero.objects.bulk_create(
        Pasajero(reserva=reserva, tarifa_aplicada=valor, **datos)
        for datos, valor in zip(pasajeros, valores, strict=True)
    )
    registrar(
        "reserva.crear",
        reserva.codigo,
        viaje=viaje.pk,
        cupos=len(pasajeros),
        total=str(reserva.total),
        canal=reserva.canal,
    )
    return reserva


def bloquear(reserva_id):
    """Bloquea primero el viaje y luego la reserva. Usar dentro de una transacción."""
    viaje_id = Reserva.objects.values_list("viaje_id", flat=True).get(pk=reserva_id)
    viaje = Viaje.objects.select_for_update().get(pk=viaje_id)
    reserva = Reserva.objects.select_for_update().get(pk=reserva_id)
    reserva.viaje = viaje
    return reserva


@transaction.atomic
def cancelar_pendiente(reserva_id):
    reserva = bloquear(reserva_id)
    if not reserva.vigente:
        raise ReservaError("Solo se puede cancelar una reserva pendiente de pago.")
    reserva.estado = Reserva.Estado.CANCELADA
    reserva.save(update_fields=["estado"])
    registrar("reserva.cancelar", reserva.codigo)
    return reserva


def vencer_reservas():
    """Marca como vencidas las reservas sin pagar (RF-004_02). Repetirla no tiene efecto.

    Los cupos quedan libres en el instante del vencimiento, porque una reserva vencida
    no cuenta como ocupada; esta tarea deja el estado y la auditoría al día.
    """
    ids = Reserva.objects.filter(
        estado=Reserva.Estado.PENDIENTE, vence_en__lte=timezone.now()
    ).values_list("pk", flat=True)
    total = 0
    for pk in list(ids):
        with transaction.atomic():
            reserva = bloquear(pk)
            if reserva.estado != Reserva.Estado.PENDIENTE or reserva.vigente:
                continue
            reserva.estado = Reserva.Estado.VENCIDA
            reserva.save(update_fields=["estado"])
            registrar("reserva.vencer", reserva.codigo, cupos=reserva.pasajeros.count())
            total += 1
    return total
