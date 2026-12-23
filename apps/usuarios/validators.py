import re

from django.core.exceptions import ValidationError


class NumeroYSimboloValidator:
    """RF-001_01: la contraseña debe incluir un número y un símbolo."""

    def validate(self, password, user=None):
        if not re.search(r"\d", password) or not re.search(r"[^\w\s]|_", password):
            raise ValidationError(
                "La contraseña debe incluir al menos un número y un símbolo.",
                code="sin_numero_o_simbolo",
            )

    def get_help_text(self):
        return "Incluye al menos un número y un símbolo."
