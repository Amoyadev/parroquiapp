#!/bin/sh
# Levanta la app en modo producción y, si se pide, la publica con Cloudflare Tunnel.
#   scripts/publicar_demo.sh          -> solo local (http://127.0.0.1:8081), sin exponer nada
#   scripts/publicar_demo.sh rapido   -> además crea una URL pública temporal (trycloudflare.com)
#   scripts/publicar_demo.sh fijo     -> además usa el túnel nombrado (TUNNEL_TOKEN en .env.prod)
#   scripts/publicar_demo.sh detener  -> detiene el túnel público (la app local sigue arriba)
set -eu
cd "$(dirname "$0")/.."
MODO="${1:-local}"
DC="docker compose -p parroquiapp_pub -f docker-compose.prod.yml --env-file .env.prod"

[ -e .env.prod ] || scripts/generar_env_prod.sh
mkdir -p data # evita que Docker cree la carpeta como root
PUERTO=$(grep '^PUB_PORT' .env.prod | cut -d= -f2)

if [ "$MODO" = "fijo" ] && [ -z "$(grep '^TUNNEL_TOKEN=' .env.prod | cut -d= -f2-)" ]; then
  echo "Falta TUNNEL_TOKEN en .env.prod (token del túnel nombrado de Cloudflare). Ver docs/DESPLIEGUE.md §2." >&2
  exit 1
fi

if [ "$MODO" = "detener" ]; then
  $DC --profile rapido --profile fijo stop tunel-rapido tunel-fijo || true
  echo "Túnel público detenido."
  exit 0
fi

$DC up -d --build db web nginx
echo "Esperando a la aplicación..."
for _ in $(seq 1 60); do
  CODIGO=$(curl -s -o /dev/null -w '%{http_code}' -H 'X-Forwarded-Proto: https' "http://127.0.0.1:$PUERTO/health/" || true)
  [ "$CODIGO" = 200 ] && break
  sleep 1
done

# Datos de demostración (si ya existen, seed_demo avisa y no los duplica).
$DC exec -T web python manage.py seed_demo --partidas 300 || true
if [ -e data/muestras/bautizos_1929_1930.tsv ]; then
  $DC exec -T web python manage.py importar_bautizos data/muestras/bautizos_1929_1930.tsv \
    --parroquia SAS --libro 1 || true
fi

case "$MODO" in
  rapido)
    $DC --profile rapido up -d tunel-rapido
    echo "Esperando la URL pública..."
    URL=""
    for _ in $(seq 1 40); do
      URL=$($DC logs tunel-rapido 2>&1 | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1 || true)
      [ -n "$URL" ] && break
      sleep 2
    done
    echo "URL pública: ${URL:-no disponible; revise los registros del servicio tunel-rapido}"
    ;;
  fijo)
    $DC --profile fijo up -d tunel-fijo
    echo "Túnel fijo iniciado; la URL es la configurada en el panel de Cloudflare."
    ;;
  *)
    echo "Local: http://127.0.0.1:$PUERTO (enviar la cabecera X-Forwarded-Proto: https)"
    ;;
esac
echo "Usuarios demo: parroco_sas, secretaria_sas, digitador_sas (clave: DEMO_PASSWORD en .env.prod)"
