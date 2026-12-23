from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.boletos.models import Boleto
from apps.viajes.models import Viaje

from . import services


def _viajes_de_hoy():
    return Viaje.objects.filter(
        salida__date=timezone.localdate(), estado__in=Viaje.ESTADOS_ABORDAJE
    ).select_related("ruta")


@permission_required("abordaje.validar_boleto", raise_exception=True)
def validar(request):
    viajes = _viajes_de_hoy()
    if len(viajes) == 1:
        return redirect("abordaje:control", viaje_id=viajes[0].pk)
    return render(request, "abordaje/viajes.html", {"viajes": viajes})


@permission_required("abordaje.validar_boleto", raise_exception=True)
def control(request, viaje_id):
    """Escanear → ver resultado → confirmar. El escaneo por sí solo no marca el boleto."""
    viaje = get_object_or_404(Viaje.objects.select_related("ruta"), pk=viaje_id)
    resultado = None
    if request.method == "POST":
        codigo = request.POST.get("codigo", "")
        if request.POST.get("accion") == "confirmar":
            final = services.registrar_abordaje(codigo, viaje, request.user)
            if final.valido:
                messages.success(
                    request, f"Abordaje registrado: {final.boleto.pasajero.nombre_completo}"
                )
            else:
                messages.error(request, final.mensaje)
            return redirect("abordaje:control", viaje_id=viaje.pk)
        resultado = services.validar(codigo, viaje)
    boletos = viaje.boletos.exclude(estado=Boleto.Estado.CANCELADO)
    return render(
        request,
        "abordaje/control.html",
        {
            "viaje": viaje,
            "resultado": resultado,
            "abordados": boletos.filter(estado=Boleto.Estado.UTILIZADO).count(),
            "total": boletos.count(),
        },
    )
