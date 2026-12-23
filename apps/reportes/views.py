from datetime import timedelta

from django import forms
from django.contrib.auth.decorators import permission_required
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.auditoria.services import registrar
from apps.viajes.models import Ruta

from .exportar import EXPORTADORES
from .indicadores import calcular
from .models import Reporte

consulta = permission_required("reportes.consultar_indicadores", raise_exception=True)
FECHA = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class FiltroForm(forms.Form):
    fecha_inicio = forms.DateField(label="Desde", widget=FECHA)
    fecha_fin = forms.DateField(label="Hasta", widget=FECHA)
    ruta = forms.ModelChoiceField(
        label="Recorrido", queryset=Ruta.objects.all(), required=False, empty_label="Todos"
    )

    def clean(self):
        datos = super().clean()
        inicio, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
        if inicio and fin and fin < inicio:
            self.add_error("fecha_fin", "Debe ser igual o posterior a la fecha inicial.")
        return datos


@consulta
def panel(request):
    hoy = timezone.localdate()
    inicial = {"fecha_inicio": hoy - timedelta(days=30), "fecha_fin": hoy + timedelta(days=15)}
    form = FiltroForm(request.GET if "fecha_inicio" in request.GET else inicial)
    datos = None
    if form.is_valid():
        f = form.cleaned_data
        datos = calcular(f["fecha_inicio"], f["fecha_fin"], f["ruta"])
    return render(
        request,
        "reportes/panel.html",
        {
            "form": form,
            "datos": datos,
            "formatos": Reporte.Formato.choices,
            "reportes": Reporte.objects.select_related("generado_por", "ruta")[:10],
        },
    )


@consulta
@require_POST
@transaction.atomic
def generar(request):
    form = FiltroForm(request.POST)
    formato = request.POST.get("formato")
    if not form.is_valid() or formato not in Reporte.Formato.values:
        return redirect("reportes:panel")
    reporte = Reporte.objects.create(
        formato=formato, generado_por=request.user, **form.cleaned_data
    )
    registrar("reporte.generar", f"reporte {reporte.pk}", formato=formato)
    return redirect(reverse("reportes:descargar", args=[reporte.pk]))


@consulta
def descargar(request, pk):
    """Vuelve a calcular con los datos actuales y los filtros guardados."""
    reporte = get_object_or_404(Reporte.objects.select_related("ruta"), pk=pk)
    exportar, tipo = EXPORTADORES[reporte.formato]
    datos = calcular(reporte.fecha_inicio, reporte.fecha_fin, reporte.ruta)
    respuesta = HttpResponse(exportar(reporte, datos), content_type=tipo)
    nombre = f"reporte-{reporte.fecha_inicio}-a-{reporte.fecha_fin}.{reporte.formato}"
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta
