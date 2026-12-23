from datetime import timedelta

from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.auditoria.middleware import ip_cliente
from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import registrar

from .models import Usuario
from .roles import PERMISOS_VISIBLES, TURISTA

MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 10


class IngresoForm(AuthenticationForm):
    """Bloquea temporalmente tras varios intentos fallidos desde la misma dirección."""

    def clean(self):
        correo = (self.cleaned_data.get("username") or "").strip().lower()
        ip = ip_cliente(self.request) if self.request else None
        fallos = RegistroAuditoria.objects.filter(
            accion="sesion.fallida",
            objeto=correo[:120],
            ip=ip,
            fecha__gte=timezone.now() - timedelta(minutes=MINUTOS_BLOQUEO),
        ).count()
        if fallos >= MAX_INTENTOS:
            raise ValidationError(
                f"Demasiados intentos. Espera {MINUTOS_BLOQUEO} minutos o recupera tu contraseña.",
                code="bloqueado",
            )
        try:
            return super().clean()
        except ValidationError:
            registrar("sesion.fallida", correo, exito=False)
            raise


class RegistroForm(BaseUserCreationForm):
    class Meta:
        model = Usuario
        fields = ["nombre_completo", "email"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["nombre_completo"].widget.attrs["autocomplete"] = "name"
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["password1"].help_text = "Mínimo 8 caracteres, con un número y un símbolo."
        self.fields["password2"].help_text = ""

    def clean_email(self):
        correo = self.cleaned_data["email"].strip().lower()
        if Usuario.objects.filter(email__iexact=correo).exists():
            raise ValidationError("Ya existe una cuenta con este correo.")
        return correo


class CuentaInternaForm(RegistroForm):
    """El administrador crea las cuentas del personal; el registro público solo crea turistas."""

    rol = forms.ModelChoiceField(queryset=Group.objects.none(), empty_label="Selecciona un rol")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rol"].queryset = Group.objects.exclude(name=TURISTA).order_by("name")


class EditarAccesoForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["nombre_completo", "groups", "is_active"]
        labels = {"groups": "Roles"}
        help_texts = {"groups": "", "is_active": ""}
        widgets = {"groups": forms.CheckboxSelectMultiple}


class PermisosRolForm(forms.Form):
    permisos = forms.MultipleChoiceField(
        choices=list(PERMISOS_VISIBLES.items()), widget=forms.CheckboxSelectMultiple, required=False
    )


class PerfilForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["nombre_completo"]


class BajaForm(forms.Form):
    password = forms.CharField(label="Confirma tu contraseña", widget=forms.PasswordInput)

    def __init__(self, usuario, *args, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)

    def clean_password(self):
        if not self.usuario.check_password(self.cleaned_data["password"]):
            raise ValidationError("La contraseña no es correcta.")
        return self.cleaned_data["password"]
