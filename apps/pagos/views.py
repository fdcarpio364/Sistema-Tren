import uuid

from django.conf import settings
from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.auditoria.services import registrar
from apps.reservas.views import obtener_reserva

from .models import Pago
from .pasarela import NotificacionInvalida, PasarelaSimulada, obtener_pasarela
from .services import PagoError, iniciar_pago, procesar_resultado


@require_POST
def pagar(request, token):
    reserva = obtener_reserva(request, token)
    try:
        pago = iniciar_pago(reserva.pk)
    except PagoError as error:
        messages.error(request, str(error))
        return redirect("reservas:detalle", token=token)
    return redirect(obtener_pasarela().iniciar_cobro(pago))


@csrf_exempt  # La llama la pasarela, no un navegador: la autentica la firma.
@require_POST
def notificacion(request):
    request.servicio = "Pasarela de pagos"  # Identifica al servicio en la auditoría (RNF-07).
    try:
        resultado = obtener_pasarela().leer_notificacion(
            request.body, request.headers.get("X-Firma", "")
        )
        pago = procesar_resultado(resultado)
    except NotificacionInvalida:
        registrar("pago.aviso_invalido", exito=False)
        return JsonResponse({"error": "Notificación inválida"}, status=400)
    except PagoError as error:
        registrar("pago.aviso_rechazado", resultado.referencia, exito=False, motivo=str(error))
        return JsonResponse({"error": str(error)}, status=409)
    return JsonResponse({"estado": pago.estado})


def simulada(request, referencia):
    """Página de pago de prueba. Solo existe en desarrollo."""
    if not settings.PASARELA_SIMULADA_HABILITADA:
        raise Http404
    pago = get_object_or_404(Pago.objects.select_related("reserva"), referencia=referencia)
    if request.method == "POST":
        estado = "aprobado" if request.POST.get("accion") == "aprobar" else "rechazado"
        pasarela = PasarelaSimulada()
        cuerpo, firma = pasarela.crear_aviso(pago, estado, f"SIM-{uuid.uuid4().hex[:12].upper()}")
        try:
            pago = procesar_resultado(pasarela.leer_notificacion(cuerpo, firma))
        except PagoError as error:
            messages.error(request, str(error))
        else:
            if pago.estado == Pago.Estado.APROBADO:
                messages.success(request, "Pago aprobado. Tus boletos están listos.")
            elif pago.estado == Pago.Estado.POR_DEVOLVER:
                messages.error(request, f"{pago.motivo} El dinero será devuelto.")
            else:
                messages.error(
                    request, "El pago fue rechazado. Puedes intentarlo otra vez antes del vencimiento."
                )
        return redirect("reservas:detalle", token=pago.reserva.token)
    return render(request, "pagos/simulada.html", {"pago": pago})
