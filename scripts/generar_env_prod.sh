#!/bin/sh
# Genera .env.prod con secretos aleatorios. No sobrescribe uno existente.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env.prod ]; then
  echo ".env.prod ya existe; no se sobrescribe."
  exit 0
fi

token() { python3 -c "import secrets; print(secrets.token_urlsafe($1))"; }
umask 077
cat > .env.prod <<ENV
# Generado por scripts/generar_env_prod.sh. NUNCA versionar.
DJANGO_SETTINGS_MODULE=config.settings.prod
DJANGO_SECRET_KEY=$(token 64)
DJANGO_ADMIN_URL=gestion-$(python3 -c "import secrets; print(secrets.token_hex(4))")/
# Modo rápido: cualquier subdominio de trycloudflare.com. Con dominio propio, reemplazar.
DJANGO_ALLOWED_HOSTS=.trycloudflare.com,localhost,127.0.0.1
DJANGO_CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com

POSTGRES_DB=parroquiapp
POSTGRES_USER=parroquiapp
POSTGRES_PASSWORD=$(token 32)
POSTGRES_HOST=db
POSTGRES_PORT=5432

# Contraseña de TODOS los usuarios demo (seed_demo). Es la que se usa para ingresar.
DEMO_PASSWORD=$(token 14)

# Túnel con dominio propio (opcional): token del túnel nombrado de Cloudflare.
TUNNEL_TOKEN=

PUB_PORT=8081
ENV
echo ".env.prod creado (permisos 600). La clave de los usuarios demo está en DEMO_PASSWORD."
