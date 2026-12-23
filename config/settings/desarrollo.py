"""Ambiente de desarrollo (laptop con Windows 11 o Ubuntu)."""

import os

from .base import *  # noqa: F401,F403
from .base import BASE_DIR, SECRET_KEY, env_lista

DEBUG = True
ALLOWED_HOSTS = env_lista("ALLOWED_HOSTS", "localhost,127.0.0.1")

if not SECRET_KEY:
    raise RuntimeError("Falta el archivo .env. Ejecuta primero: python crear_env.py")

# SQLite solo sirve para dar un vistazo rápido: no bloquea filas y, por eso, no
# demuestra el control de reservas simultáneas. Para la defensa usa PostgreSQL.
if os.getenv("DB_ENGINE", "postgresql") == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

if not os.getenv("EMAIL_HOST"):
    # Los correos se guardan como archivos en la carpeta correos/
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = BASE_DIR / "correos"

PASARELA_SIMULADA_HABILITADA = True
