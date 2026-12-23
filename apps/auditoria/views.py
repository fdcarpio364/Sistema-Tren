from django import forms
from django.contrib.auth.decorators import permission_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render

from .models import RegistroAuditoria


class FiltroAuditoriaForm(forms.Form):
    desde = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    resultado = forms.ChoiceField(
        required=False, choices=[("", "Todos"), *RegistroAuditoria.Resultado.choices]
    )
    texto = forms.CharField(required=False, label="Usuario, acción o referencia")


@permission_required("auditoria.view_registroauditoria", raise_exception=True)
def lista(request):
    registros = RegistroAuditoria.objects.all()
    form = FiltroAuditoriaForm(request.GET)
    if form.is_valid():
        datos = form.cleaned_data
        if datos["desde"]:
            registros = registros.filter(fecha__date__gte=datos["desde"])
        if datos["hasta"]:
            registros = registros.filter(fecha__date__lte=datos["hasta"])
        if datos["resultado"]:
            registros = registros.filter(resultado=datos["resultado"])
        if datos["texto"]:
            t = datos["texto"].strip()
            registros = registros.filter(
                Q(actor__icontains=t) | Q(accion__icontains=t) | Q(objeto__icontains=t)
            )
    pagina = Paginator(registros, 25).get_page(request.GET.get("pagina"))
    return render(request, "auditoria/lista.html", {"form": form, "pagina": pagina})
