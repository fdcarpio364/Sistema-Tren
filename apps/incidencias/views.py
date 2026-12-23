from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.viajes.models import Viaje

from . import services
from .forms import IncidenciaForm, ResolverForm
from .models import Incidencia

reporta = permission_required("incidencias.reportar_incidencia", raise_exception=True)
atiende = permission_required("incidencias.atender_incidencia", raise_exception=True)
PERMISOS_CONSULTA = ("incidencias.reportar_incidencia", "incidencias.atender_incidencia")


def _exigir_consulta(request):
    if not any(request.user.has_perm(p) for p in PERMISOS_CONSULTA):
        raise PermissionDenied


def lista(request):
    _exigir_consulta(request)
    incidencias = Incidencia.objects.select_related("viaje__ruta", "reportada_por")
    estado = request.GET.get("estado", "")
    if estado in Incidencia.Estado.values:
        incidencias = incidencias.filter(estado=estado)
    return render(
        request,
        "incidencias/lista.html",
        {
            "pagina": Paginator(incidencias, 15).get_page(request.GET.get("pagina")),
            "estado": estado,
            "estados": Incidencia.Estado.choices,
            "viajes": Viaje.objects.exclude(estado=Viaje.Estado.BORRADOR)
            .select_related("ruta")
            .order_by("-salida")[:15],
        },
    )


@reporta
def crear(request, viaje_id):
    viaje = get_object_or_404(Viaje.objects.exclude(estado=Viaje.Estado.BORRADOR), pk=viaje_id)
    form = IncidenciaForm(
        request.POST if request.method == "POST" else None,
        viaje=viaje,
        puede_operar=request.user.has_perm("viajes.operar_viaje"),
    )
    if request.method == "POST" and form.is_valid():
        try:
            incidencia = services.reportar(form.save(commit=False), request.user)
            messages.success(request, "Incidencia registrada.")
            return redirect("incidencias:detalle", pk=incidencia.pk)
        except services.IncidenciaError as error:
            messages.error(request, str(error))
    return render(request, "formulario.html", {"form": form, "titulo": f"Reportar: {viaje}"})


def detalle(request, pk):
    _exigir_consulta(request)
    incidencia = get_object_or_404(
        Incidencia.objects.select_related(
            "viaje__ruta", "boleto", "reportada_por", "atendida_por"
        ),
        pk=pk,
    )
    return render(
        request, "incidencias/detalle.html", {"incidencia": incidencia, "form": ResolverForm()}
    )


@atiende
@require_POST
def atender(request, pk):
    get_object_or_404(Incidencia, pk=pk)
    resultado = ""
    if request.POST.get("accion") == "resolver":
        form = ResolverForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Escribe el resultado para resolver la incidencia.")
            return redirect("incidencias:detalle", pk=pk)
        resultado = form.cleaned_data["resultado"]
    try:
        services.atender(pk, request.user, resultado)
        messages.success(request, "Incidencia actualizada.")
    except services.IncidenciaError as error:
        messages.error(request, str(error))
    return redirect("incidencias:detalle", pk=pk)


@permission_required("viajes.operar_viaje", raise_exception=True)
@require_POST
def avanzar(request, viaje_id):
    get_object_or_404(Viaje, pk=viaje_id)
    try:
        viaje = services.avanzar_viaje(viaje_id)
        messages.success(request, f"El viaje ahora está {viaje.get_estado_display().lower()}.")
    except services.IncidenciaError as error:
        messages.error(request, str(error))
    return redirect("viajes:detalle_operacion", pk=viaje_id)
