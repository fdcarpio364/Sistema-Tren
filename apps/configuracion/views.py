from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.shortcuts import redirect, render

from apps.auditoria.services import registrar

from .models import Parametro


class ParametrosForm(forms.Form):
    minutos_reserva = forms.IntegerField(
        label=Parametro.PREDETERMINADOS["minutos_reserva"][1], min_value=2, max_value=1440
    )
    max_pasajeros_reserva = forms.IntegerField(
        label=Parametro.PREDETERMINADOS["max_pasajeros_reserva"][1], min_value=1, max_value=50
    )


@permission_required("configuracion.change_parametro", raise_exception=True)
def editar(request):
    actuales = {clave: Parametro.obtener(clave) for clave in Parametro.PREDETERMINADOS}
    form = ParametrosForm(request.POST or None, initial=actuales)
    if request.method == "POST" and form.is_valid():
        for clave, valor in form.cleaned_data.items():
            if valor != actuales[clave]:
                Parametro.objects.update_or_create(pk=clave, defaults={"valor": valor})
                registrar("parametro.modificar", clave, anterior=actuales[clave], nuevo=valor)
        messages.success(request, "Políticas actualizadas.")
        return redirect("configuracion:editar")
    return render(
        request, "formulario.html", {"form": form, "titulo": "Políticas de reserva y venta"}
    )
