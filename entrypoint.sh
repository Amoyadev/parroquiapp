#!/bin/sh
# Recolecta los estáticos en el volumen compartido con nginx y ejecuta el comando.
set -e
python manage.py collectstatic --noinput >/dev/null
exec "$@"
