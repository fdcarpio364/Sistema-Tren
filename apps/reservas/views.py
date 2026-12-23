from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.auditoria.services import registrar
from apps.boletos.pdf import boletos_pdf
from apps.configuracion.models import Parametro
from apps.pagos.services import PagoError, cobrar_efectivo
from apps.viajes.models import Viaje

from .forms import ContactoForm, RecuperarReservaForm, pasajeros_formset
from .models import Reserva
from .services import ReservaError, cancelar_pendiente, crear_reserva

vende_boleteria = permission_required("reservas.vender_boleteria", raise_exception=True)


def obtener_reserva(request, token):
    """Devuelve la reserva si quien consulta puede verla (RN-19, RNF-06).

    Las compras con cuenta exigen ser su titular o personal autorizado. Las de invitado
    se abren con el enlace secreto que solo recibe quien compró.
    """
    reserva = get_object_or_404(
        Reserva.objects.select_related("viaje__ruta__origen", "viaje__ruta__destino"), token=token
    )
    if reserva.usuario_id and reserva.usuario_id != request.user.pk:
        if not request.user.has_perm("reservas.vender_boleteria"):
            registrar("reserva.acceso_denegado", reserva.codigo, exito=False)
            raise Http404
    return reserva


def reservar(request, viaje_id):
    viaje = get_object_or_404(
        Viaje.objects.en_venta().select_related("ruta__origen", "ruta__destino"), pk=viaje_id
    )
    asistida = request.user.has_perm("reservas.vender_boleteria")
    maximo = Parametro.obtener(Parametro.MAX_PASAJEROS)
    try:
        cantidad = min(max(int(request.GET.get("pasajeros", 1)), 1), maximo)
    except ValueError:
        cantidad = 1

    inicial = {}
    if request.user.is_authenticated and not asistida:
        inicial = {
            "contacto_nombre": request.user.nombre_completo,
            "contacto_email": request.user.email,
        }
    datos = request.POST if request.method == "POST" else None
    contacto = ContactoForm(datos, initial=inicial)
    tarifas = viaje.tarifas_vigentes()
    pasajeros = pasajeros_formset(cantidad)(
        datos,
        prefix="p",
        form_kwargs={"tarifas": tarifas, "fecha_viaje": viaje.fecha_local, "empty_permitted": False},
    )
    if request.method == "POST" and contacto.is_valid() and pasajeros.is_valid():
        try:
            reserva = crear_reserva(
                viaje_id=viaje.pk,
                pasajeros=[f.datos() for f in pasajeros],
                contacto=contacto.cleaned_data,
                usuario=request.user if request.user.is_authenticated and not asistida else None,
                operador=request.user if asistida else None,
            )
            return redirect("reservas:detalle", token=reserva.token)
        except ReservaError as error:
            messages.error(request, str(error))
    return render(
        request,
        "reservas/reservar.html",
        {
            "viaje": viaje,
            "contacto": contacto,
            "pasajeros": pasajeros,
            "cantidad": cantidad,
            "opciones": range(1, maximo + 1),
            "disponibles": viaje.contar_disponibles(),
            "minutos": Parametro.obtener(Parametro.MINUTOS_RESERVA),
        },
    )


def detalle(request, token):
    reserva = obtener_reserva(request, token)
    return render(
        request,
        "reservas/detalle.html",
        {
            "reserva": reserva,
            "pasajeros": reserva.pasajeros.all(),
            "boletos": [
                b for p in reserva.pasajeros.prefetch_related("boletos") for b in p.boletos.all()
            ],
            "retraso": reserva.viaje.incidencias.filter(tipo="retraso")
            .values_list("minutos_retraso", flat=True)
            .first(),
            "ultimo_pago": reserva.pagos.order_by("-iniciado_en").first(),
        },
    )


@require_POST
def cancelar(request, token):
    reserva = obtener_reserva(request, token)
    try:
        cancelar_pendiente(reserva.pk)
        messages.success(request, "Reserva cancelada. Los cupos quedaron libres.")
    except ReservaError as error:
        messages.error(request, str(error))
    return redirect("reservas:detalle", token=token)


def descargar_boletos(request, token):
    reserva = obtener_reserva(request, token)
    if reserva.estado != Reserva.Estado.PAGADA:
        raise Http404
    respuesta = HttpResponse(boletos_pdf(reserva), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="boletos-{reserva.codigo}.pdf"'
    return respuesta


@login_required
def mis_reservas(request):
    reservas = request.user.reservas.select_related("viaje__ruta")
    pagina = Paginator(reservas, 10).get_page(request.GET.get("pagina"))
    return render(request, "reservas/mis_reservas.html", {"pagina": pagina})


def recuperar(request):
    """RU-08: recuperar los boletos de una compra sin cuenta."""
    form = RecuperarReservaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        reserva = Reserva.objects.filter(
            codigo=form.cleaned_data["codigo"].strip().upper(),
            contacto_email__iexact=form.cleaned_data["email"],
        ).first()
        if reserva:
            return redirect("reservas:detalle", token=reserva.token)
        registrar("reserva.recuperar", form.cleaned_data["codigo"], exito=False)
        form.add_error(None, "No encontramos una reserva con ese código y correo.")
    return render(request, "reservas/recuperar.html", {"form": form})


# --- Boletería ------------------------------------------------------------------


@vende_boleteria
def boleteria(request):
    viajes = Viaje.objects.en_venta().con_cupos().select_related("ruta")[:15]
    reservas = Reserva.objects.select_related("viaje__ruta")
    texto = request.GET.get("q", "").strip()
    if texto:
        reservas = reservas.filter(codigo__iexact=texto) | reservas.filter(
            contacto_nombre__icontains=texto
        )
    return render(
        request,
        "reservas/boleteria.html",
        {"viajes": viajes, "reservas": reservas[:15], "q": texto},
    )


@vende_boleteria
@require_POST
def cobrar(request, token):
    reserva = get_object_or_404(Reserva, token=token)
    try:
        cobrar_efectivo(reserva.pk, request.user)
        messages.success(request, "Cobro registrado. Los boletos ya se pueden imprimir.")
    except PagoError as error:
        messages.error(request, str(error))
    return redirect("reservas:detalle", token=token)
