from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from apps.auditoria.services import registrar


@receiver(user_logged_in)
def al_ingresar(sender, request, user, **kwargs):
    registrar("sesion.iniciar", user.email, usuario=user)


@receiver(user_logged_out)
def al_salir(sender, request, user, **kwargs):
    if user:
        registrar("sesion.cerrar", user.email, usuario=user)
