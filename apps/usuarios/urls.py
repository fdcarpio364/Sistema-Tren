from django.contrib.auth import views as auth
from django.urls import path, reverse_lazy

from . import views
from .forms import IngresoForm

app_name = "usuarios"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("registro/", views.registro, name="registro"),
    path(
        "ingresar/",
        auth.LoginView.as_view(
            template_name="usuarios/ingresar.html",
            authentication_form=IngresoForm,
            redirect_authenticated_user=True,
        ),
        name="ingresar",
    ),
    path("salir/", auth.LogoutView.as_view(), name="salir"),
    path("perfil/", views.perfil, name="perfil"),
    path("desactivar/", views.desactivar, name="desactivar"),
    path(
        "cambiar-clave/",
        auth.PasswordChangeView.as_view(
            template_name="formulario.html",
            extra_context={"titulo": "Cambiar contraseña"},
            success_url=reverse_lazy("usuarios:perfil"),
        ),
        name="cambiar_clave",
    ),
    path(
        "recuperar/",
        auth.PasswordResetView.as_view(
            template_name="usuarios/recuperar.html",
            email_template_name="usuarios/correo_recuperar.txt",
            subject_template_name="usuarios/correo_recuperar_asunto.txt",
            success_url=reverse_lazy("usuarios:recuperar_enviado"),
        ),
        name="recuperar",
    ),
    path(
        "recuperar/enviado/",
        auth.PasswordResetDoneView.as_view(template_name="usuarios/recuperar_enviado.html"),
        name="recuperar_enviado",
    ),
    path(
        "recuperar/<uidb64>/<token>/",
        auth.PasswordResetConfirmView.as_view(
            template_name="usuarios/recuperar_confirmar.html",
            success_url=reverse_lazy("usuarios:ingresar"),
        ),
        name="recuperar_confirmar",
    ),
    path("personal/", views.lista, name="lista"),
    path("personal/nuevo/", views.crear_interno, name="crear_interno"),
    path("personal/<int:pk>/", views.editar_acceso, name="editar_acceso"),
    path("roles/<int:pk>/", views.editar_rol, name="editar_rol"),
]
