"""Ambiente de producción (Ubuntu 24.04, NGINX + Gunicorn, HTTPS obligatorio)."""

from .base import *  # noqa: F401,F403
from .base import ALLOWED_HOSTS, CLAVE_CIFRADO, PASARELA_SECRETO, SECRET_KEY

for nombre, valor in {
    "SECRET_KEY": SECRET_KEY,
    "CLAVE_CIFRADO": CLAVE_CIFRADO,
    "PASARELA_SECRETO": PASARELA_SECRETO,
    "ALLOWED_HOSTS": ALLOWED_HOSTS,
}.items():
    if not valor:
        raise RuntimeError(f"Falta configurar {nombre} en el ambiente de producción.")

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
