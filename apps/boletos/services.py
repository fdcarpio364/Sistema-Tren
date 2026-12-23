import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse

from apps.auditoria.services import registrar

from .models import Boleto
from .pdf import boletos_pdf

logger = logging.getLogger(__name__)


def emitir_boletos(reserva):
    """Crea un boleto por pasajero (RN-03, RN-04). Se llama dentro de la confirmación del pago."""
    boletos = [
        Boleto.objects.create(pasajero=p, viaje=reserva.viaje, precio=p.tarifa_aplicada)
        for p in reserva.pasajeros.all()
    ]
    registrar("boleto.emitir", reserva.codigo, boletos=[b.codigo_manual for b in boletos])
    # El correo sale solo si la compra quedó guardada; si falla, la compra no se pierde.
    transaction.on_commit(lambda: enviar_boletos(reserva))
    return boletos


def enviar_boletos(reserva):
    contexto = {
        "reserva": reserva,
        "enlace": settings.SITIO_URL + reverse("reservas:detalle", args=[reserva.token]),
    }
    correo = EmailMessage(
        subject=f"Tus boletos del Tren de la Libertad ({reserva.codigo})",
        body=render_to_string("boletos/correo.txt", contexto),
        to=[reserva.contacto_email],
    )
    try:
        correo.attach(f"boletos-{reserva.codigo}.pdf", boletos_pdf(reserva), "application/pdf")
        correo.send()
        registrar("boleto.enviar", reserva.codigo)
        return True
    except Exception:
        logger.exception("No se pudo enviar el correo de la reserva %s", reserva.codigo)
        registrar("boleto.enviar", reserva.codigo, exito=False)
        return False
