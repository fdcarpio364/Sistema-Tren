from contextvars import ContextVar

from django.conf import settings

_solicitud = ContextVar("solicitud_actual", default=None)


def solicitud_actual():
    return _solicitud.get()


def ip_cliente(request):
    """Detrás de NGINX la dirección real llega en X-Real-IP (ver despliegue/nginx.conf)."""
    if settings.DETRAS_DE_PROXY and request.headers.get("X-Real-IP"):
        return request.headers["X-Real-IP"]
    return request.META.get("REMOTE_ADDR") or None


class ContextoAuditoriaMiddleware:
    """Permite que los servicios sepan quién hizo la operación sin recibir la solicitud."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        marca = _solicitud.set(request)
        try:
            return self.get_response(request)
        finally:
            _solicitud.reset(marca)
