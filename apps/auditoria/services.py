from .middleware import ip_cliente, solicitud_actual
from .models import RegistroAuditoria


def registrar(accion, objeto="", *, exito=True, usuario=None, actor="", **detalle):
    """Guarda una operación crítica. No incluir en `detalle` datos personales de pasajeros."""
    request = solicitud_actual()
    if usuario is None and request is not None and request.user.is_authenticated:
        usuario = request.user
    actor = actor or getattr(request, "servicio", "")
    if not actor:
        actor = usuario.email if usuario else ("Invitado" if request else "Servicio automático")
    return RegistroAuditoria.objects.create(
        usuario=usuario,
        actor=actor[:150],
        accion=accion,
        objeto=str(objeto)[:120],
        resultado="exito" if exito else "rechazo",
        detalle=detalle,
        ip=ip_cliente(request) if request else None,
    )
