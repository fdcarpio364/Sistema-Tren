from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import Group
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.auditoria.services import registrar

from . import roles
from .forms import (
    BajaForm,
    CuentaInternaForm,
    EditarAccesoForm,
    PerfilForm,
    PermisosRolForm,
    RegistroForm,
)
from .models import Usuario

gestiona_accesos = permission_required("usuarios.gestionar_accesos", raise_exception=True)


@login_required
def inicio(request):
    """Lleva a cada persona a la pantalla principal de su rol."""
    destinos = [
        ("reservas.vender_boleteria", "reservas:boleteria"),
        ("abordaje.validar_boleto", "abordaje:validar"),
        ("viajes.gestionar_oferta", "viajes:panel"),
        ("viajes.operar_viaje", "viajes:operacion"),
        ("incidencias.atender_incidencia", "incidencias:lista"),
        ("reportes.consultar_indicadores", "reportes:panel"),
        ("auditoria.view_registroauditoria", "auditoria:lista"),
    ]
    for permiso, destino in destinos:
        if request.user.has_perm(permiso):
            return redirect(destino)
    return redirect("reservas:mis_reservas")


@transaction.atomic
def registro(request):
    if request.user.is_authenticated:
        return redirect("usuarios:inicio")
    form = RegistroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        usuario.groups.add(Group.objects.get_or_create(name=roles.TURISTA)[0])
        registrar("usuario.registrar", usuario.email, usuario=usuario)
        login(request, usuario)
        messages.success(request, "Tu cuenta está lista.")
        return redirect("usuarios:inicio")
    return render(request, "usuarios/registro.html", {"form": form})


@login_required
def perfil(request):
    form = PerfilForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Datos actualizados.")
        return redirect("usuarios:perfil")
    return render(request, "usuarios/perfil.html", {"form": form})


@login_required
@transaction.atomic
def desactivar(request):
    """RF-001_03: se bloquea el acceso y se conservan reservas y boletos."""
    form = BajaForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = request.user
        usuario.is_active = False
        usuario.fecha_baja = timezone.now()
        usuario.save(update_fields=["is_active", "fecha_baja"])
        registrar("usuario.desactivar", usuario.email, usuario=usuario)
        logout(request)
        messages.success(request, "Tu cuenta quedó desactivada.")
        return redirect("viajes:portada")
    return render(request, "usuarios/desactivar.html", {"form": form})


@gestiona_accesos
def lista(request):
    usuarios = Usuario.objects.prefetch_related("groups")
    texto = request.GET.get("q", "").strip()
    if texto:
        usuarios = usuarios.filter(email__icontains=texto) | usuarios.filter(
            nombre_completo__icontains=texto
        )
    pagina = Paginator(usuarios, 20).get_page(request.GET.get("pagina"))
    return render(
        request,
        "usuarios/lista.html",
        {"pagina": pagina, "q": texto, "roles": Group.objects.order_by("name")},
    )


@gestiona_accesos
@transaction.atomic
def crear_interno(request):
    form = CuentaInternaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        rol = form.cleaned_data["rol"]
        usuario.groups.add(rol)
        registrar("usuario.crear_interno", usuario.email, rol=rol.name)
        messages.success(request, f"Cuenta creada para {usuario.nombre_completo}.")
        return redirect("usuarios:lista")
    return render(request, "formulario.html", {"form": form, "titulo": "Nueva cuenta del personal"})


@gestiona_accesos
@transaction.atomic
def editar_acceso(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario.is_superuser and not request.user.is_superuser:
        messages.error(request, "Solo un superusuario puede modificar esa cuenta.")
        return redirect("usuarios:lista")
    anterior = {"roles": sorted(g.name for g in usuario.groups.all()), "activo": usuario.is_active}
    form = EditarAccesoForm(request.POST or None, instance=usuario)
    if request.method == "POST" and form.is_valid():
        if usuario == request.user and (
            not form.cleaned_data["is_active"] or "groups" in form.changed_data
        ):
            messages.error(request, "No puedes cambiar tus propios roles ni desactivar tu cuenta.")
            return redirect("usuarios:editar_acceso", pk=pk)
        form.save()
        nuevo = {"roles": sorted(g.name for g in usuario.groups.all()), "activo": usuario.is_active}
        registrar("usuario.modificar_acceso", usuario.email, anterior=anterior, nuevo=nuevo)
        messages.success(request, "Acceso actualizado.")
        return redirect("usuarios:lista")
    return render(
        request, "formulario.html", {"form": form, "titulo": f"Acceso de {usuario.nombre_completo}"}
    )


@gestiona_accesos
@transaction.atomic
def editar_rol(request, pk):
    rol = get_object_or_404(Group, pk=pk)
    visibles = roles.permisos_por_codigo(roles.PERMISOS_VISIBLES)
    ids = set(rol.permissions.values_list("pk", flat=True))
    actuales = sorted(c for c, p in visibles.items() if p.pk in ids)
    form = PermisosRolForm(request.POST if request.method == "POST" else None, initial={"permisos": actuales})
    if request.method == "POST" and form.is_valid():
        nuevos = sorted(form.cleaned_data["permisos"])
        propio = request.user.groups.filter(pk=rol.pk).exists() and not request.user.is_superuser
        if propio and "usuarios.gestionar_accesos" not in nuevos:
            messages.error(request, "No puedes quitar a tu propio rol la gestión de accesos.")
            return redirect("usuarios:editar_rol", pk=pk)
        rol.permissions.set([visibles[c] for c in nuevos])
        registrar("rol.modificar_permisos", rol.name, anterior=actuales, nuevo=nuevos)
        messages.success(request, f"Permisos de «{rol.name}» actualizados.")
        return redirect("usuarios:lista")
    return render(request, "formulario.html", {"form": form, "titulo": f"Permisos: {rol.name}"})
