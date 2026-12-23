"""Configuración común a todos los ambientes. Los valores sensibles vienen de .env."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(nombre, defecto=False):
    return os.getenv(nombre, str(defecto)).strip().lower() in {"1", "true", "si", "sí", "yes"}


def env_lista(nombre, defecto=""):
    return [v.strip() for v in os.getenv(nombre, defecto).split(",") if v.strip()]


SECRET_KEY = os.getenv("SECRET_KEY", "")
# Clave Fernet para cifrar documentos y teléfonos. Si se pierde, esos datos no se recuperan.
CLAVE_CIFRADO = os.getenv("CLAVE_CIFRADO", "")
DEBUG = False
ALLOWED_HOSTS = env_lista("ALLOWED_HOSTS")
# Dirección pública, usada en los enlaces de los correos y en el retorno de la pasarela.
SITIO_URL = os.getenv("SITIO_URL", "http://localhost:8000").rstrip("/")
DETRAS_DE_PROXY = env_bool("DETRAS_DE_PROXY", False)
CSRF_TRUSTED_ORIGINS = env_lista("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "apps.auditoria",
    "apps.configuracion",
    "apps.usuarios",
    "apps.viajes",
    "apps.reservas",
    "apps.pagos",
    "apps.boletos",
    "apps.abordaje",
    "apps.incidencias",
    "apps.reportes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.auditoria.middleware.ContextoAuditoriaMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("DB_NAME", "tren_libertad"),
        "USER": os.getenv("DB_USER", "postgres"),
        "PASSWORD": os.getenv("DB_PASSWORD", ""),
        "HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "usuarios.Usuario"
LOGIN_URL = "usuarios:ingresar"
LOGIN_REDIRECT_URL = "usuarios:inicio"
LOGOUT_REDIRECT_URL = "viajes:portada"
PASSWORD_RESET_TIMEOUT = 30 * 60  # RF-001_02: enlace vigente durante 30 minutos

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "apps.usuarios.validators.NumeroYSimboloValidator"},
]

LANGUAGE_CODE = "es-ec"
TIME_ZONE = "America/Guayaquil"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "Tren de la Libertad <boletos@example.com>")

# Pasarela de pagos: ruta de la clase adaptadora. Para usar un proveedor real se
# escribe otro adaptador con la misma interfaz y se cambia este valor.
PASARELA_PAGOS = os.getenv("PASARELA_PAGOS", "apps.pagos.pasarela.PasarelaSimulada")
PASARELA_SECRETO = os.getenv("PASARELA_SECRETO", "")
# La pasarela simulada aprueba cobros sin dinero real: solo se habilita en desarrollo.
PASARELA_SIMULADA_HABILITADA = False

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"consola": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {"apps": {"handlers": ["consola"], "level": "INFO"}},
}
