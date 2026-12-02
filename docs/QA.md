# Plan de QA — Parroquiapp Fase 0

Cómo verificar que la demo cumple lo especificado. Tres niveles: automático, manual y de seguridad.
Estado al 02-12-2026: **194 pruebas automáticas en verde**; lo manual y el escaneo ZAP están pendientes.

## 1. Automático (cada cambio)

```bash
docker compose exec web pytest                  # 194 pruebas
docker compose run --rm -v "$PWD":/app web sh -c 'ruff check . && ruff format --check . && bandit -q -r apps config -c pyproject.toml'
docker compose run --rm web pip-audit -r requirements.txt
scripts/check_deploy.sh                         # check --deploy con settings de producción
```

Qué cubre cada archivo de `tests/`:

| Archivo | Verifica |
| --- | --- |
| `test_acceso.py` | Toda URL privada (descubierta automáticamente) redirige al login; login genérico; logout solo POST |
| `test_axes.py` | Bloqueo tras 5 intentos fallidos |
| `test_scoping.py` | Un usuario no ve partidas de otra parroquia, ni siquiera siendo superusuario |
| `test_busqueda.py` | Nombre sin tildes/mayúsculas, tipeo errado, RUT con/sin formato, RUT inválido, paginado, filtros, matrimonio por ambos contrayentes, escape de HTML, límite por minuto, auditoría, IDOR |
| `test_certificados.py` | Folio correlativo por parroquia/año, marca de agua, copia inmutable, hash de integridad, CSRF, 404/403 propios |
| `test_matriz_permisos.py` | **Rol × URL**: 4 roles × 7 acciones con el estado HTTP esperado |
| `test_auditoria.py`, `test_importador.py`, `test_seed.py`, `test_rut.py`, `test_texto.py` | Bitácora inmutable, importador (línea de continuación, 74 partidas), seed, RUT, normalización |

## 2. Manual — condiciones de aceptación (`planProyecto.md`)

Ejecutar sobre la demo levantada (`scripts/publicar_demo.sh`). Marcar cada una.

| # | Prueba | Resultado esperado | ✔ |
| --- | --- | --- | --- |
| CA-1 | Ingresar como `secretaria_sas` | Home con navbar vertical y tres tarjetas con cifras | ☐ |
| CA-2 | Equivocar la clave 5 veces | Mensaje de bloqueo; queda `LOGIN_FALLIDO` en auditoría | ☐ |
| CA-3 | Con `secretaria_otra`, pegar la URL de una ficha de San Alberto | Página 404 (no 403); queda `ACCESO_DENEGADO` | ☐ |
| CA-4 | Bautizos → buscar `jose perez` | Aparece "José Pérez…" | ☐ |
| CA-5 | Buscar un RUT con puntos, sin puntos, y uno con dígito mal | Los dos primeros hallan lo mismo; el tercero muestra error | ☐ |
| CA-6 | Abrir una ficha | Libro, folio, partida, datos, padres/padrinos y notas marginales | ☐ |
| CA-7 | Emitir e imprimir | Folio único, marca "SIN VALIDEZ", queda `IMPRIMIR` | ☐ |
| CA-8 | Esperar 15 min sin actividad | Vuelve al login | ☐ |
| CA-9 | Clonar el repo en otro equipo y correr `scripts/publicar_demo.sh` | Demo funcionando | ☐ |
| CA-10 | Revisar cabeceras (ver 3) | HSTS, CSP, X-Frame-Options, cookies seguras | ☐ |

Pruebas de impresión (no automatizables): imprimir/guardar como PDF desde Chrome y Firefox en A4 y
Carta; verificar que la hoja cabe en una página, que no salen la barra de botones ni la navbar y que la
marca de agua es legible.

Pruebas por rol: repetir CA-1, CA-6 y CA-7 con `parroco_sas` y `digitador_sas` (el digitador **no** debe
ver el botón *Emitir certificado*), y con `admin` (no debe ver Bautizos/Confirmación/Matrimonio).

## 3. Seguridad (OWASP)

```bash
# Cabeceras (CA-10) contra la demo local
curl -sI -H 'X-Forwarded-Proto: https' http://127.0.0.1:8081/login/ | grep -iE 'strict|content-security|x-frame|nosniff|set-cookie'
```

| Pendiente | Cómo | Estado |
| --- | --- | --- |
| Escaneo **OWASP ZAP baseline** contra el entorno de producción | `docker run --rm -t zaproxy/zap-stable zap-baseline.py -t <URL>` (la URL del túnel) y corregir hallazgos | ☐ sin ejecutar |
| Revisión manual de A01 (acceso) en cada vista nueva | La matriz de `test_matriz_permisos.py` debe crecer con cada URL | continuo |
| Probar `nginx/prod.conf` (TLS propio) | Solo si se despliega sin Cloudflare | ☐ sin verificar |
| `REVOKE UPDATE/DELETE` sobre la auditoría con un rol de BD distinto del dueño | Definir `AUDITORIA_ROL_BD_APP` en el despliegue real | ☐ sin verificar |

## 4. Deuda técnica conocida (candidata a refactor)

- **Límite de búsquedas** cuenta eventos de auditoría en la base: correcto y consistente entre workers, pero
  agrega una consulta por búsqueda. Si molesta, pasar a caché (Redis) en Fase 1.
- **Anuladas**: se excluyen de búsqueda, ficha y conteos. Definir si el párroco debe poder verlas.
- **Certificado de partida en BORRADOR**: hoy se emite con la advertencia "pendiente de validación".
  Para producción debería exigirse partida `VALIDADA`.
- **Cambio de contraseña obligatorio** (`debe_cambiar_clave`): el campo existe, falta el flujo.
- **2FA** (`django-otp`): instalado, no exigido. Obligatorio antes de datos reales.
- **Matrimonio**: la búsqueda por RUT/nombre mira a ambos contrayentes, pero la ficha de "otros
  sacramentos" solo enlaza por el primer contrayente.
- **Búsqueda difusa**: usa similitud de trigramas por palabra (umbral por defecto de PostgreSQL).
  Con millones de partidas conviene medir el p95 (objetivo < 500 ms) y ajustar índices.
