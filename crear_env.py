"""Crea el archivo .env con claves aleatorias. No sobrescribe uno existente."""

import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet

destino = Path(__file__).resolve().parent / ".env"
if destino.exists():
    sys.exit("Ya existe un archivo .env; no se modificó.")

plantilla = (destino.parent / ".env.example").read_text(encoding="utf-8")
destino.write_text(
    plantilla.replace("SECRET_KEY=\n", f"SECRET_KEY={secrets.token_urlsafe(50)}\n")
    .replace("CLAVE_CIFRADO=\n", f"CLAVE_CIFRADO={Fernet.generate_key().decode()}\n")
    .replace("PASARELA_SECRETO=\n", f"PASARELA_SECRETO={secrets.token_urlsafe(32)}\n"),
    encoding="utf-8",
)
print("Archivo .env creado. Ahora escribe en él tu contraseña de PostgreSQL (DB_PASSWORD).")
