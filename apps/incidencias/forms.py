from django import forms

from apps.abordaje.services import buscar_boleto

from .models import Incidencia


class IncidenciaForm(forms.ModelForm):
    codigo_boleto = forms.CharField(
        label="Código del boleto (opcional)", required=False, max_length=40
    )

    class Meta:
        model = Incidencia
        fields = ["tipo", "minutos_retraso", "descripcion"]
        labels = {"minutos_retraso": "Minutos de retraso"}
        help_texts = {"minutos_retraso": "Solo si es un retraso."}
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, viaje, puede_operar, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.viaje = viaje
        if not puede_operar:
            # Retrasar o cancelar cambia el estado del viaje: es tarea del operador.
            reservados = {Incidencia.Tipo.RETRASO, Incidencia.Tipo.CANCELACION}
            self.fields["tipo"].choices = [
                c for c in self.fields["tipo"].choices if c[0] not in reservados
            ]
            del self.fields["minutos_retraso"]

    def clean(self):
        datos = super().clean()
        if "minutos_retraso" in self.fields:
            if datos.get("tipo") == Incidencia.Tipo.RETRASO:
                if not datos.get("minutos_retraso") and "minutos_retraso" not in self.errors:
                    self.add_error("minutos_retraso", "Indica los minutos de retraso.")
            else:
                datos["minutos_retraso"] = None
        return datos

    def clean_codigo_boleto(self):
        codigo = self.cleaned_data["codigo_boleto"]
        if codigo:
            boleto = buscar_boleto(codigo)
            if boleto is None or boleto.viaje_id != self.instance.viaje_id:
                raise forms.ValidationError("Ese boleto no pertenece a este viaje.")
            self.instance.boleto = boleto
        return codigo


class ResolverForm(forms.Form):
    resultado = forms.CharField(
        label="Resultado de la atención", max_length=1000, widget=forms.Textarea(attrs={"rows": 3})
    )
