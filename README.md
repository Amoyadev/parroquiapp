# Parroquiapp — Registro Sacramental (Fase 0)

Demostración del registro de partidas sacramentales (bautismo, confirmación, matrimonio) de la
Parroquia San Alberto de Sicilia. Django 5.2 + PostgreSQL 17, todo en Docker.

> **Datos:** la demo usa datos **sintéticos**. No suba datos reales al repositorio (`data/` está
> excluido por `.gitignore`). Documentos de diseño: [`docs/`](docs/).

## Requisitos

- Docker y Docker Compose v2.
- No se necesita Python en el equipo: la aplicación corre en `python:3.13-slim`.

## Configuración (`.env`)

```bash
cp .env.example .env
# Editar .env: DJANGO_SECRET_KEY, POSTGRES_PASSWORD y DEMO_PASSWORD (mínimo 12 caracteres)
python3 -c "import secrets; print(secrets.token_urlsafe(64))"   # para DJANGO_SECRET_KEY
```

`.env` nunca se versiona. `NGINX_PORT` (por defecto 8080) es el puerto del equipo donde se publica
nginx; PostgreSQL **no** se expone al equipo.

## Puesta en marcha (desarrollo, HTTP)

```bash
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_demo --partidas 300      # --reset para regenerar
docker compose exec web python manage.py importar_bautizos \
    data/muestras/bautizos_1929_1930.tsv --parroquia SAS --libro 1      # --dry-run para simular
```

Abrir <http://localhost:8080/> (salud: <http://localhost:8080/health/>).

`seed_demo` acepta `--partidas N` (bautizos a generar; por defecto 1500), `--reset` (borra solo los
datos marcados como demo y regenera) y `--semilla`. El importador deja las partidas en estado
`BORRADOR` y las marca como demo, de modo que `seed_demo --reset` también las elimina.

### Usuarios demo

Todos usan la contraseña definida en `DEMO_PASSWORD`.

| Usuario | Rol | Parroquia |
| --- | --- | --- |
| `parroco_sas` | Párroco | San Alberto de Sicilia |
| `secretaria_sas` | Secretaría | San Alberto de Sicilia |
| `digitador_sas` | Digitador | San Alberto de Sicilia |
| `secretaria_otra` | Secretaría | Parroquia ficticia (prueba de alcance) |
| `admin` | Administrador del sistema | — (no ve datos sacramentales) |

El admin de Django está en `/gestion-dev/` (en producción la ruta se define con `DJANGO_ADMIN_URL`).

## Importador de bautizos

```bash
python manage.py importar_bautizos <ruta.tsv> --parroquia <codigo> --libro <numero> [--dry-run]
```

TSV con encabezado `N.º, Fecha de Bautismo, Nombre del Bautizado, Padres, Padrinos, Sacerdote`
(fechas `dd/mm/aaaa`). Una línea que no empieza con `<número><TAB>` se une al registro anterior.
Es idempotente (omite `(libro, n.º de partida)` existentes), transaccional, y una fila con error
aborta todo. Registra un `EventoAuditoria` `CAMBIO_DATOS` solo con conteos.

## Calidad y seguridad

```bash
docker compose exec web pytest                         # pruebas
docker compose exec web ruff check .                   # estilo / lint
docker compose exec web bandit -q -c pyproject.toml -r apps config
docker compose exec web pip-audit -r requirements.txt --disable-pip
scripts/check_deploy.sh                                # check --deploy con config.settings.prod
```

Dependencias fijadas con hashes (`requirements.in` -> `pip-compile --generate-hashes`):

```bash
docker run --rm -v "$PWD":/w -w /w python:3.13-slim sh -c \
  'pip install pip-tools && pip-compile --generate-hashes --allow-unsafe -o requirements.txt requirements.in \
   && pip-compile --generate-hashes --allow-unsafe -o requirements-dev.txt requirements-dev.in'
```

## Estructura

`config/` (settings base/dev/prod) · `apps/` (core, cuentas, territorial, sacramentos, auditoria,
certificados) · `templates/` · `static/` (Bootstrap 5.3, Bootstrap Icons, HTMX 2 locales) ·
`nginx/` · `tests/` · `docs/`.

## Publicar en una URL (gratis, para demo y QA)

```bash
scripts/publicar_demo.sh rapido    # levanta en modo producción y entrega https://xxxx.trycloudflare.com
scripts/publicar_demo.sh detener   # baja el túnel público
```

Guía completa, opciones gratuitas y limitaciones en [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md);
plan de pruebas en [`docs/QA.md`](docs/QA.md).

## Producción

`config.settings.prod` incluye toda la configuración de la spec §5.1 (HTTPS, HSTS, cookies seguras,
CSP). Requiere `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_ADMIN_URL` y TLS en nginx
(`nginx/prod.conf`, sin verificar aún). Para revocar `UPDATE/DELETE` sobre la auditoría, defina
`AUDITORIA_ROL_BD_APP` (rol de BD de la app, distinto del dueño de las tablas) antes de migrar.
