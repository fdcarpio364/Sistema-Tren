from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from apps.auditoria.services import registrar
from apps.boletos.models import Boleto

from .forms import BuscarViajeForm, EstacionForm, RutaForm, TarifaForm, ViajeForm
from .models import Estacion, Ruta, Tarifa, Viaje, cupo_ocupado

gestiona_oferta = permission_required("viajes.gestionar_oferta", raise_exception=True)
opera_viaje = permission_required("viajes.operar_viaje", raise_exception=True)


# --- Público -----------------------------------------------------------------


def portada(request):
    """RU-02: consulta de fechas, horarios, tarifas y cupos vigentes."""
    form = BuscarViajeForm(request.GET if request.GET else None, initial={"pasajeros": 1})
    viajes = Viaje.objects.en_venta().con_cupos().select_related("ruta__origen", "ruta__destino")
    cantidad = 1
    if form.is_valid():
        cantidad = form.cleaned_data["pasajeros"]
        if form.cleaned_data["fecha"]:
            viajes = viajes.filter(salida__date=form.cleaned_data["fecha"])
    viajes = list(viajes[:20])
    for viaje in viajes:
        viaje.tarifas = viaje.tarifas_vigentes()
        viaje.alcanza = viaje.disponibles >= cantidad and bool(viaje.tarifas)
    return render(
        request, "viajes/portada.html", {"form": form, "viajes": viajes, "cantidad": cantidad}
    )


# --- Configuración de la oferta ------------------------------------------------


@gestiona_oferta
def panel(request):
    viajes = Viaje.objects.con_cupos().select_related("ruta").order_by("-salida")
    return render(
        request,
        "viajes/panel.html",
        {
            "pagina": Paginator(viajes, 15).get_page(request.GET.get("pagina")),
            "rutas": Ruta.objects.select_related("origen", "destino"),
            "estaciones": Estacion.objects.all(),
            "tarifas": Tarifa.objects.select_related("ruta"),
        },
    )


FORMULARIOS = {
    "estacion": (EstacionForm, Estacion, "estación"),
    "ruta": (RutaForm, Ruta, "ruta"),
    "tarifa": (TarifaForm, Tarifa, "tarifa"),
    "viaje": (ViajeForm, Viaje, "viaje"),
}


@gestiona_oferta
@transaction.atomic
def editar(request, tipo, pk=None):
    """Alta y edición de estaciones, rutas, tarifas y viajes."""
    clase, modelo, nombre = FORMULARIOS[tipo]
    objeto = get_object_or_404(modelo.objects.select_for_update(), pk=pk) if pk else None
    form = clase(request.POST or None, instance=objeto)
    if request.method == "POST" and form.is_valid():
        anterior = {c: str(form.initial.get(c, "")) for c in form.changed_data} if pk else {}
        objeto = form.save()
        registrar(
            f"{tipo}.{'modificar' if pk else 'crear'}",
            f"{tipo} {objeto.pk}",
            anterior=anterior,
            nuevo={c: str(form.cleaned_data[c]) for c in form.changed_data},
        )
        messages.success(request, "Cambios guardados.")
        return redirect("viajes:panel")
    titulo = f"Editar {nombre}" if pk else f"Registrar {nombre}"
    return render(request, "formulario.html", {"form": form, "titulo": titulo})


@gestiona_oferta
@require_POST
@transaction.atomic
def publicar(request, pk):
    """El borrador se ofrece al público solo después de esta revisión (RU-30, RN-22)."""
    viaje = get_object_or_404(Viaje.objects.select_for_update(), pk=pk)
    if viaje.estado != Viaje.Estado.BORRADOR:
        messages.error(request, "Solo se publican viajes en borrador.")
    elif viaje.salida <= timezone.now():
        messages.error(request, "La hora de salida ya pasó.")
    elif not viaje.tarifas_vigentes():
        messages.error(request, "La ruta no tiene tarifas vigentes para esa fecha.")
    else:
        viaje.estado = Viaje.Estado.PROGRAMADO
        viaje.save(update_fields=["estado"])
        registrar("viaje.publicar", f"viaje {viaje.pk}")
        messages.success(request, "Viaje publicado.")
    return redirect("viajes:panel")


# --- Operación -----------------------------------------------------------------


@opera_viaje
def operacion(request):
    fecha = parse_date(request.GET.get("fecha", "") or "") or timezone.localdate()
    viajes = (
        Viaje.objects.filter(salida__date=fecha)
        .exclude(estado=Viaje.Estado.BORRADOR)
        .con_cupos()
        .select_related("ruta")
    )
    return render(
        request,
        "viajes/operacion.html",
        {
            "fecha": fecha,
            "anterior": fecha - timedelta(days=1),
            "siguiente": fecha + timedelta(days=1),
            "viajes": viajes,
        },
    )


@opera_viaje
def detalle_operacion(request, pk):
    viaje = get_object_or_404(Viaje.objects.con_cupos().select_related("ruta"), pk=pk)
    boletos = (
        Boleto.objects.filter(viaje=viaje)
        .exclude(estado=Boleto.Estado.CANCELADO)
        .select_related("pasajero")
        .order_by("pasajero__nombre_completo")
    )
    conteo = viaje.reservas.filter(cupo_ocupado()).aggregate(
        vendidos=Count("pasajeros", filter=Q(estado="pagada")),
        retenidos=Count("pasajeros", filter=Q(estado="pendiente")),
    )
    abordados = sum(1 for b in boletos if b.estado == Boleto.Estado.UTILIZADO)
    return render(
        request,
        "viajes/detalle_operacion.html",
        {"viaje": viaje, "boletos": boletos, "abordados": abordados, "incidencias": viaje.incidencias.all(), **conteo},
    )
