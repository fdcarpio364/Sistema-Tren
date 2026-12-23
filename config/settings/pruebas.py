"""Ambiente de pruebas automatizadas. No necesita .env, salvo los datos de PostgreSQL."""

import os

from cryptography.fernet import Fernet

from .base import *  # noqa: F401,F403
from .base import BASE_DIR

SECRET_KEY = "clave-solo-para-pruebas"
CLAVE_CIFRADO = Fernet.generate_key().decode()
PASARELA_SECRETO = "secreto-solo-para-pruebas"
PASARELA_SIMULADA_HABILITADA = True
ALLOWED_HOSTS = ["testserver"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

if os.getenv("DB_ENGINE", "postgresql") == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "pruebas.sqlite3"}}
