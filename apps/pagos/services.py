from django.db import transaction
from django.utils import timezone

from apps.auditoria.services import registrar
from apps.boletos.services import emitir_boletos
from apps.reservas.models import Reserva
from apps.reservas.services import bloquear

from .models import Pago


class PagoError(Exception):
    """El mensaje se puede mostrar al usuario."""


@transaction.atomic
def iniciar_pago(reserva_id):
    reserva = bloquear(reserva_id)
    _exigir_vigente(reserva)
    pago = Pago.objects.create(reserva=reserva, metodo=Pago.Metodo.TARJETA, monto=reserva.total)
    registrar("pago.iniciar", reserva.codigo, referencia=str(pago.referencia), monto=str(pago.monto))
    return pago


@transaction.atomic
def cobrar_efectivo(reserva_id, operador):
    reserva = bloquear(reserva_id)
    _exigir_vigente(reserva)
    pago = Pago.objects.create(
        reserva=reserva,
        metodo=Pago.Metodo.EFECTIVO,
        monto=reserva.total,
        estado=Pago.Estado.APROBADO,
        registrado_por=operador,
        procesado_en=timezone.now(),
    )
    registrar("pago.efectivo", reserva.codigo, monto=str(pago.monto))
    _confirmar(reserva)
    return pago


@transaction.atomic
def procesar_resultado(resultado):
    """Aplica una sola vez la respuesta verificada de la pasarela (RN-07, RF-005_03).

    Devuelve el pago actualizado. Si el aviso se repite, no cambia nada.
    """
    reserva_id = (
        Pago.objects.filter(referencia=resultado.referencia)
        .values_list("reserva_id", flat=True)
        .first()
    )
    if reserva_id is None:
        raise PagoError("Referencia no reconocida.")
    reserva = bloquear(reserva_id)
    pago = Pago.objects.select_for_update().get(referencia=resultado.referencia)

    if pago.estado != Pago.Estado.INICIADO or resultado.estado == "pendiente":
        return pago

    if Pago.objects.filter(transaccion_externa=resultado.transaccion).exists():
        raise PagoError("La transacción ya pertenece a otro pago.")

    pago.transaccion_externa = resultado.transaccion
    pago.procesado_en = timezone.now()

    if resultado.estado == "rechazado":
        return _cerrar(pago, Pago.Estado.RECHAZADO, "La pasarela rechazó el pago.")
    if resultado.monto != pago.monto:
        # El cobro existe, pero no corresponde a esta reserva: no se confirma la compra.
        return _cerrar(pago, Pago.Estado.POR_DEVOLVER, "El monto cobrado no coincide.")

    if not reserva.vigente:
        # El pago llegó tarde. Se acepta solo si el viaje sigue en venta y quedan cupos.
        vencida = reserva.estado in (Reserva.Estado.PENDIENTE, Reserva.Estado.VENCIDA)
        hay_cupo = reserva.viaje.contar_disponibles() >= reserva.pasajeros.count()
        if not (vencida and reserva.viaje.a_la_venta and hay_cupo):
            return _cerrar(
                pago, Pago.Estado.POR_DEVOLVER, "La reserva ya no estaba disponible al confirmar."
            )

    _cerrar(pago, Pago.Estado.APROBADO, "")
    _confirmar(reserva)
    return pago


def _exigir_vigente(reserva):
    if not reserva.vigente:
        raise PagoError("La reserva venció o ya no está pendiente de pago.")
    if not reserva.viaje.a_la_venta:
        raise PagoError("Este viaje ya no está a la venta.")


def _cerrar(pago, estado, motivo):
    pago.estado = estado
    pago.motivo = motivo
    pago.save(update_fields=["estado", "motivo", "transaccion_externa", "procesado_en"])
    registrar(
        f"pago.{estado}",
        pago.reserva.codigo,
        exito=estado == Pago.Estado.APROBADO,
        referencia=str(pago.referencia),
        monto=str(pago.monto),
        motivo=motivo,
    )
    return pago


def _confirmar(reserva):
    reserva.estado = Reserva.Estado.PAGADA
    reserva.save(update_fields=["estado"])
    registrar("reserva.pagar", reserva.codigo, total=str(reserva.total))
    emitir_boletos(reserva)
