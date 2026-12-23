from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("El correo es obligatorio.")
        usuario = self.model(email=email.strip().lower(), **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, email, password=None, **extra):
        return self.create_user(email, password, is_superuser=True, **extra)

    def get_by_natural_key(self, email):
        return self.get(email__iexact=(email or "").strip())


class Usuario(AbstractBaseUser, PermissionsMixin):
    """Cuenta de acceso. Los roles son los grupos de Django (`groups`)."""

    email = models.EmailField("correo electrónico", unique=True)
    nombre_completo = models.CharField(max_length=150)
    is_active = models.BooleanField("cuenta habilitada", default=True)
    creado_en = models.DateTimeField(default=timezone.now, editable=False)
    fecha_baja = models.DateTimeField(null=True, blank=True, editable=False)

    objects = UsuarioManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["nombre_completo"]

    class Meta:
        verbose_name = "usuario"
        ordering = ["nombre_completo"]
        permissions = [("gestionar_accesos", "Puede gestionar usuarios, roles y permisos")]
        constraints = [
            models.UniqueConstraint(Lower("email"), name="usuario_correo_unico"),
        ]

    def __str__(self):
        return self.nombre_completo

    @property
    def nombres_roles(self):
        if self.is_superuser:
            return "Superusuario"
        return ", ".join(g.name for g in self.groups.all()) or "Sin rol"
