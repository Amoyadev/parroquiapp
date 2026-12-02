#!/bin/sh
# Verifica la configuración de producción con variables de ejemplo (no usa secretos reales).
docker compose run --rm -v "$PWD":/app \
  -e DJANGO_SETTINGS_MODULE=config.settings.prod \
  -e DJANGO_SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(64))')" \
  -e DJANGO_ALLOWED_HOSTS=registro.ejemplo.cl \
  -e DJANGO_ADMIN_URL=gestion-prueba-x7k2/ \
  web python manage.py check --deploy
