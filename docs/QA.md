# Plan de QA — Parroquiapp Fase 0

Cómo verificar que la demo cumple lo especificado. Tres niveles: automático, manual y de seguridad.
Estado al 02-12-2026: **614 pruebas automáticas en verde**; lo manual y el escaneo ZAP están pendientes.

## 1. Automático (cada cambio)

```bash
docker compose exec web pytest                  # 614 pruebas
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
| CA-11 | Abrir el inicio | Fecha de hoy, título litúrgico, santo, evangelio destacado con su cita; lecturas y reflexión se despliegan al hacer clic | ☐ |
| CA-12 | Mirar «Registros añadidos» | Total y por sacramento; gráficos por mes (12) y por semana (8); el mes/semana actual en dorado | ☐ |
| CA-13 | Menú lateral | Las 3 consultas intactas y, separado, el botón dorado **Añadir** (solo párroco, secretaría y digitador) | ☐ |
| CA-14 | Añadir → Un bautizo; guardar con datos válidos | Va a la ficha con aviso «se guardó como borrador»; aparece en la búsqueda y suma en los gráficos | ☐ |
| CA-15 | Guardar una partida repetida, una fecha futura y un RUT mal | Mensajes claros y campos en rojo; no se guarda | ☐ |
| CA-16 | Descargar la plantilla, completarla y subirla (Libro N°) | Vista previa con conteos y tabla; «Guardar N registros» los crea como borrador | ☐ |
| CA-17 | Subir una planilla con una fecha mal escrita | Indica la fila de Excel; no deja guardar nada | ☐ |
| CA-21 | Bautizos → buscar «soto» y completar Presbítero; hacer clic en una fila | Tabla tipo Excel con RUT parcial (`12.***.***-5`); la fila se destaca y se abre un panel grande con sus datos | ☐ |
| CA-22 | Buscar solo con «Libro N°» (sin partida, nombre ni presbítero) | Pide un dato que acote; no lista nada | ☐ |
| CA-23 | En una ficha, botón **Editar**; cambiar el nombre y guardar | Cambia todo menos el RUT, la parroquia y el libro; aparece en «Historial de cambios» | ☐ |
| CA-24 | Como secretaría, corregir una partida validada | Vuelve a «Sin validar» y avisa | ☐ |
| CA-25 | Añadir: tres tarjetas con su recuento y, abajo, últimos registros por pestaña | Botón «Editar» en la fila abre cajas; Guardar actualiza la fila | ☐ |
| CA-26 | En cada opción de Añadir, botón **Agregar masivo (Excel)** | Lleva a la plantilla y carga del mismo sacramento (bautizos, confirmaciones, matrimonios) | ☐ |
| CA-27 | Como `parroco_sas`: menú **Validar** (verde, con la cantidad) y aviso en el inicio | Lista de borradores; solo el párroco la ve (secretaría y digitador reciben 403) | ☐ |
| CA-28 | Revisar un registro y pulsar «Validar: el sacramento se realizó» | Pasa a Validada con quién y cuándo (en la ficha); salta al siguiente pendiente | ☐ |
| CA-29 | Rechazar un registro sin motivo, y luego con motivo | Sin motivo no se anula; con motivo queda anulada, sale de las búsquedas y el motivo queda en el historial | ☐ |
| CA-30 | Validar varios (casillas + «Confirmo que revisé») | Valida solo los marcados; sin la confirmación no hace nada | ☐ |
| CA-31 | Inicio: dejar la pantalla abierta unos minutos | Se ven dos retratos de San Alberto; cada 3 minutos cambian por otros dos distintos (de siete), con un desvanecido suave | ☐ |
| CA-32 | Inicio: cuadro del clima bajo las imágenes (PC) o línea sobre la fecha (celular) | Temperatura, estado con su ícono, «Comuna - Región» y «Open-Meteo.com»; si el proveedor falla, el inicio sigue sin el cuadro | ☐ |
| CA-33 | Abrir el ingreso sin sesión | Sin frase; fecha, temperatura, «Comuna - Región» y el día litúrgico (santo y evangelio). No se crea ninguna sesión | ☐ |
| CA-34 | Dejar una pantalla abierta ~13 minutos sin tocarla | Aparece «Su sesión vencerá en m:ss»; «Seguir conectado» la renueva; sin hacer nada, vence y lo dice | ☐ |
| CA-35 | Escribir en un formulario largo durante más de 15 minutos | La sesión no vence mientras hay actividad | ☐ |
| CA-36 | Cerrar sesión y pulsar «atrás» del navegador | No muestra datos de la sesión anterior (páginas con `no-store`) | ☐ |
| CA-37 | Inicio: línea «Ingresó desde … · Ingreso anterior …» | Ciudad/país (si Cloudflare los envía), dispositivo e IP parcial; sirve para reconocer accesos ajenos | ☐ |
| CA-19 | Menú → **Info** (abajo, sobre «Salir») | «Información importante» en café con soga; 4 toggles (Fiesta, Meditación, Evangelio, Oraciones); sin «leer más» | ☐ |
| CA-20 | En Info, abrir los enlaces recomendados y de referencia | vatican.va, Aleteia, Código de Derecho Canónico y Catecismo abren en pestaña nueva | ☐ |
| CA-18 | Dejar la sesión vencer y buscar | Lleva al login con la página entera (no lo mete dentro del panel) | ☐ |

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

- **Lectura del día:** depende de `feed.evangelizo.org`. Sus condiciones de reutilización no están publicadas;
  confirmar con Evangelizo.org antes de un uso más allá de la demo. Si cae, el inicio sigue funcionando sin ella.
- **Carga masiva:** los tres sacramentos. Una persona se reutiliza solo si el RUT ya existe; sin RUT se crea una nueva (puede duplicar a quien ya figura sin RUT). Falta una herramienta para unir duplicados.
- **Registrar, cargar y editar:** todo entra como borrador; falta la pantalla del párroco para validar. Editar una partida validada (sin ser párroco) la devuelve a borrador.
- **Edición:** no permite mover una partida de libro ni de parroquia; hoy se haría por administración.
- **RUT parcial:** la tabla muestra `12.***.***-5`; la ficha completa lo muestra entero a quien tiene permiso. Falta un «modo público» que oculte también nombres de padres si el monitor mira al visitante.
- **«Registros añadidos»** se mide por fecha de ingreso al sistema. Las partidas demo tienen fechas repartidas
  artificialmente en el último año (`dispersar_fechas_demo`) para que los gráficos tengan forma.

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
