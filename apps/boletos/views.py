from uuid import UUID

from django.contrib.auth.decorators import permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from .models import Boleto

consulta_boletos = permission_required("boletos.view_boleto", raise_exception=True)


@consulta_boletos
def lista(request):
    """Equivale a boletos/Index.vue del proyecto en Laravel, con búsqueda y filtro."""
    boletos = Boleto.objects.select_related(
        "pasajero__reserva", "viaje__ruta__origen", "viaje__ruta__destino"
    )
    texto = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "")
    if texto:
        condicion = (
            Q(pasajero__nombre_completo__icontains=texto)
            | Q(codigo_manual=texto.replace("-", "").upper())
            | Q(pasajero__reserva__codigo=texto.upper())
        )
        try:
            condicion |= Q(codigo=UUID(texto))
        except ValueError:
            pass
        boletos = boletos.filter(condicion)
    if estado in Boleto.Estado.values:
        boletos = boletos.filter(estado=estado)
    return render(
        request,
        "boletos/lista.html",
        {
            "pagina": Paginator(boletos, 15).get_page(request.GET.get("pagina")),
            "q": texto,
            "estado": estado,
            "estados": Boleto.Estado.choices,
        },
    )


@consulta_boletos
def detalle(request, codigo):
    boleto = get_object_or_404(
        Boleto.objects.select_related(
            "pasajero__reserva", "viaje__ruta__origen", "viaje__ruta__destino"
        ),
        codigo=codigo,
    )
    return render(request, "boletos/detalle.html", {"boleto": boleto})
