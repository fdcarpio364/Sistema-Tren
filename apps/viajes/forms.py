from django import forms
from django.utils import timezone

from .models import Estacion, Ruta, Tarifa, Viaje

FECHA = {"type": "date"}


class BuscarViajeForm(forms.Form):
    fecha = forms.DateField(required=False, widget=forms.DateInput(attrs=FECHA, format="%Y-%m-%d"))
    pasajeros = forms.IntegerField(min_value=1, max_value=50, initial=1)


class EstacionForm(forms.ModelForm):
    class Meta:
        model = Estacion
        fields = ["nombre", "ciudad"]


class RutaForm(forms.ModelForm):
    class Meta:
        model = Ruta
        fields = ["nombre", "origen", "destino", "descripcion", "activa"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}


class TarifaForm(forms.ModelForm):
    class Meta:
        model = Tarifa
        fields = ["ruta", "tipo_pasajero", "valor", "vigente_desde", "vigente_hasta"]
        widgets = {
            "vigente_desde": forms.DateInput(attrs=FECHA, format="%Y-%m-%d"),
            "vigente_hasta": forms.DateInput(attrs=FECHA, format="%Y-%m-%d"),
        }


class ViajeForm(forms.ModelForm):
    class Meta:
        model = Viaje
        fields = ["ruta", "salida", "capacidad"]
        widgets = {
            "salida": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["ruta"].queryset = Ruta.objects.filter(activa=True)
        self.con_reservas = bool(self.instance.pk and self.instance.reservas.exists())
        if self.con_reservas:
            # Cambiar la fecha afecta a pasajeros con boleto: eso es una reprogramación.
            for campo in ("ruta", "salida"):
                self.fields[campo].disabled = True
                self.fields[campo].help_text = "No se puede cambiar: el viaje ya tiene reservas."

    def clean_salida(self):
        salida = self.cleaned_data["salida"]
        if not self.con_reservas and salida <= timezone.now():
            raise forms.ValidationError("La salida debe ser una fecha futura.")
        return salida

    def clean_capacidad(self):
        capacidad = self.cleaned_data["capacidad"]
        if self.instance.pk:
            ocupados = self.instance.contar_ocupados()
            if capacidad < ocupados:
                raise forms.ValidationError(f"Ya hay {ocupados} cupos vendidos o reservados.")
        return capacidad
