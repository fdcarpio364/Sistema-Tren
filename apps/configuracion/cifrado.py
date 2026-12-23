"""Campo de texto cifrado en la base de datos (secciones 12 y 14.1 del caso)."""

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import models


def _fernet():
    return Fernet(settings.CLAVE_CIFRADO.encode())


class TextoCifradoField(models.TextField):
    """Cifra al guardar y descifra al leer. No permite buscar por su contenido."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return _fernet().encrypt(value.encode()).decode() if value else value

    def from_db_value(self, value, expression, connection):
        return _fernet().decrypt(value.encode()).decode() if value else value
