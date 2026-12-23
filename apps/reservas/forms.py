from django import forms
from django.utils.formats import localize

from apps.viajes.models import TipoPasajero

from .models import Pasajero

# Edades supuestas para las tarifas especiales (RN-10); confirmar con la entidad.
EDAD_MAXIMA_NINO = 11
EDAD_MINIMA_ADULTO_MAYOR = 65


def cedula_valida(numero):
    """Verifica provincia y dígito verificador de la cédula ecuatoriana."""
    if not (numero.isascii() and numero.isdigit() and len(numero) == 10):
        return False
    provincia = int(numero[:2])
    if not (1 <= provincia <= 24 or provincia == 30) or int(numero[2]) > 5:
        return False
    suma = 0
    for i, digito in enumerate(map(int, numero[:9])):
        valor = digito * 2 if i % 2 == 0 else digito
        suma += valor - 9 if valor > 9 else valor
    return (10 - suma % 10) % 10 == int(numero[9])


class ContactoForm(forms.Form):
    contacto_nombre = forms.CharField(
        label="Nombre", max_length=150, widget=forms.TextInput(attrs={"autocomplete": "name"})
    )
    contacto_email = forms.EmailField(
        label="Correo electrónico",
        help_text="Aquí enviaremos los boletos.",
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    contacto_telefono = forms.CharField(
        label="Teléfono (opcional)",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel"}),
    )


class PasajeroForm(forms.Form):
    nombre_completo = forms.CharField(label="Nombre completo", max_length=150)
    tipo = forms.ChoiceField(label="Tipo de pasajero")
    fecha_nacimiento = forms.DateField(
        label="Fecha de nacimiento",
        required=False,
        help_text="Solo para tarifas de niños y adultos mayores. No se guarda.",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    tipo_documento = forms.ChoiceField(label="Documento", choices=Pasajero.Documento)
    documento = forms.CharField(label="Número de documento", max_length=20)
    procedencia = forms.CharField(
        label="Procedencia", max_length=80, help_text="Ciudad o país de donde viene."
    )

    use_required_attribute = True

    def __init__(self, *args, tarifas, fecha_viaje, **kwargs):
        super().__init__(*args, **kwargs)
        self.fecha_viaje = fecha_viaje
        self.fields["tipo"].choices = [
            (valor, f"{nombre} · ${localize(tarifas[valor])}")
            for valor, nombre in TipoPasajero.choices
            if valor in tarifas
        ]

    def clean_documento(self):
        return self.cleaned_data["documento"].strip().upper()

    def clean(self):
        datos = super().clean()
        tipo, clase, numero = (datos.get(c) for c in ("tipo", "tipo_documento", "documento"))
        if tipo == TipoPasajero.NACIONAL and clase == Pasajero.Documento.PASAPORTE:
            self.add_error("tipo_documento", "La tarifa nacional requiere cédula.")
        elif clase == Pasajero.Documento.CEDULA and numero and not cedula_valida(numero):
            self.add_error("documento", "La cédula no es válida. Revisa los 10 dígitos.")

        if tipo in (TipoPasajero.NINO, TipoPasajero.ADULTO_MAYOR):
            nacimiento = datos.get("fecha_nacimiento")
            if not nacimiento:
                if "fecha_nacimiento" not in self.errors:
                    self.add_error("fecha_nacimiento", "Es necesaria para aplicar esta tarifa.")
            else:
                viaje = self.fecha_viaje
                edad = viaje.year - nacimiento.year
                edad -= (viaje.month, viaje.day) < (nacimiento.month, nacimiento.day)
                if edad < 0:
                    self.add_error("fecha_nacimiento", "Revisa la fecha.")
                elif tipo == TipoPasajero.NINO and edad > EDAD_MAXIMA_NINO:
                    self.add_error("tipo", f"Aplica hasta los {EDAD_MAXIMA_NINO} años.")
                elif tipo == TipoPasajero.ADULTO_MAYOR and edad < EDAD_MINIMA_ADULTO_MAYOR:
                    self.add_error("tipo", f"Aplica desde los {EDAD_MINIMA_ADULTO_MAYOR} años.")
        return datos

    def datos(self):
        """Datos que se guardan: la fecha de nacimiento se verifica y se descarta."""
        return {k: v for k, v in self.cleaned_data.items() if k != "fecha_nacimiento"}


class BasePasajerosFormSet(forms.BaseFormSet):
    def clean(self):
        vistos = set()
        for form in self.forms:
            numero = form.cleaned_data.get("documento") if form.is_valid() else None
            if numero and numero in vistos:
                raise forms.ValidationError("Hay dos pasajeros con el mismo documento.")
            vistos.add(numero)


def pasajeros_formset(cantidad):
    return forms.formset_factory(
        PasajeroForm,
        formset=BasePasajerosFormSet,
        extra=cantidad,
        min_num=0,
        max_num=cantidad,
        validate_max=True,
        absolute_max=cantidad,
    )


class RecuperarReservaForm(forms.Form):
    codigo = forms.CharField(label="Código de reserva", max_length=8)
    email = forms.EmailField(label="Correo usado en la compra")
