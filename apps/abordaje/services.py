from dataclasses import dataclass
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.auditoria.services import registrar
from apps.boletos.models import Boleto

from .models import Abordaje


@dataclass
class Validacion:
    valido: bool
    mensaje: str
    boleto: Boleto | None = None


def buscar_boleto(texto, bloquear=False):
    """Acepta el contenido del QR (UUID) o el código manual de 8 caracteres."""
    texto = (texto or "").strip()
    boletos = Boleto.objects.select_related("viaje__ruta", "pasajero")
    if bloquear:
        boletos = boletos.select_for_update(of=("self",))
    try:
        return boletos.filter(codigo=UUID(texto)).first()
    except ValueError:
        return boletos.filter(codigo_manual=texto.replace("-", "").upper()).first()


def comprobar(boleto, viaje):
    """Aplica RN-05, RN-06 y RN-13 sin modificar nada."""
    if boleto is None:
        return Validacion(False, "Boleto no reconocido")
    if boleto.estado == Boleto.Estado.UTILIZADO:
        abordaje = Abordaje.objects.filter(boleto=boleto).first()
        hora = f" a las {timezone.localtime(abordaje.fecha_hora):%H:%M}" if abordaje else ""
        return Validacion(False, f"Boleto ya utilizado{hora}", boleto)
    if boleto.estado == Boleto.Estado.CANCELADO:
        return Validacion(False, "Boleto cancelado", boleto)
    if boleto.viaje_id != viaje.pk:
        return Validacion(False, f"El boleto es para otro viaje: {boleto.viaje}", boleto)
    if viaje.estado not in viaje.ESTADOS_ABORDAJE:
        return Validacion(False, f"El viaje está {viaje.get_estado_display().lower()}", boleto)
    if viaje.fecha_local != timezone.localdate():
        return Validacion(False, "El viaje no es de hoy", boleto)
    return Validacion(True, "Boleto válido", boleto)


def validar(texto, viaje):
    resultado = comprobar(buscar_boleto(texto), viaje)
    registrar(
        "boleto.validar",
        resultado.boleto.codigo_manual if resultado.boleto else (texto or "")[:40],
        exito=resultado.valido,
        viaje=viaje.pk,
        resultado=resultado.mensaje,
    )
    return resultado


@transaction.atomic
def registrar_abordaje(codigo, viaje, validador):
    """Vuelve a comprobar el boleto ya bloqueado y lo marca como utilizado (RF-007_03).

    Si dos dispositivos confirman a la vez, el segundo espera y recibe «ya utilizado».
    """
    resultado = comprobar(buscar_boleto(codigo, bloquear=True), viaje)
    if resultado.valido:
        boleto = resultado.boleto
        Abordaje.objects.create(boleto=boleto, viaje=viaje, validador=validador)
        boleto.estado = Boleto.Estado.UTILIZADO
        boleto.save(update_fields=["estado"])
        resultado.mensaje = "Abordaje registrado"
    registrar(
        "abordaje.registrar",
        resultado.boleto.codigo_manual if resultado.boleto else (codigo or "")[:40],
        exito=resultado.valido,
        viaje=viaje.pk,
        resultado=resultado.mensaje,
    )
    return resultado
