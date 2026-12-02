# Bitácora — Parroquiapp

Registro cronológico de decisiones, cambios y hallazgos. Lo más reciente al final.

---

## 02-12-2026 — Inicio del proyecto y decisiones de arquitectura

**Qué se hizo**
- Se creó [`planProyecto.md`](planProyecto.md) tomando la estructura del informe de Estibapp
  (ficha, contexto, problemática, roles, alcance, modelo, arquitectura, seguridad, roadmap, aceptación).
- Se creó [`ESPECIFICACIONES_TECNICAS.md`](ESPECIFICACIONES_TECNICAS.md) como documento de ejecución
  para la Fase 0.

**Decisiones**
1. **Django 5.2 LTS + PostgreSQL 17**, no Go. El volumen esperado (decenas de millones de partidas)
   es de lectura y se resuelve con índices en PostgreSQL; Django entrega seguridad por defecto y
   velocidad de desarrollo. Go queda reservado para servicios aislados (pipeline IA, API pública) si
   las métricas lo justifican. No se planifica migrar la aplicación.
2. **Multi-parroquia desde el modelo de datos**, aunque la demo muestre solo San Alberto de Sicilia.
3. **La partida es la unidad** (libro/folio/número), Persona es enlace; RUT opcional.
4. **Nada se borra**: anulación por estado y notas marginales, como en el libro físico.
5. **Auditoría append-only** de búsquedas, fichas e impresiones desde la Fase 0.
6. **Datos de la demo: sintéticos** con formato real. Datos reales solo con autorización y en
   infraestructura de Fase 1 (dato sensible, Ley 19.628 / Ley 21.719).
7. Seguridad guiada por **OWASP Top 10 2025**, meta ASVS nivel 2.

**Pendientes de definición** — ver `planProyecto.md` §17 (autorización diocesana, base legal,
validez canónica de firma electrónica, acceso a ClaveÚnica).

---

## 02-12-2026 — Implementación de los Sprints 0, 1 y 2 e importador de bautizos

**Qué se construyó**
- **Sprint 0:** proyecto Django 5.2 (settings `base/dev/prod`, `django-environ`), usuario personalizado,
  Dockerfile multi-stage (`python:3.13-slim`, usuario no-root), `docker-compose.yml` (`db`, `web`, `nginx`),
  dependencias con hashes, Bootstrap 5.3.3 / Bootstrap Icons 1.11.3 / HTMX 2.0.4 vendorizados (verificados:
  cabeceras de versión y tamaños reales), `/health/`, `ruff`/`pytest`/`bandit`/`pip-audit`.
  `check --deploy` con `prod` sin observaciones (W021 silenciada a propósito: `SECURE_HSTS_PRELOAD=False` por spec).
- **Sprint 1:** apps `cuentas`, `territorial`, `auditoria` (append-only a nivel de modelo y queryset; `REVOKE`
  opcional por `AUDITORIA_ROL_BD_APP`); login con mensaje genérico, `django-axes` (5 intentos / 15 min),
  validadores (mín. 12), sesión de 15 min; middleware de login obligatorio con lista blanca; grupos de roles
  por migración de datos; navbar vertical y home.
- **Sprint 2:** modelos sacramentales con herencia multitabla, índices trigram/btree (extensiones `pg_trgm` y
  `unaccent` en la migración), utilidades de RUT y normalización de nombres, `visibles_para`, admin de solo
  lectura (solo `dev`), permisos por rol, conteos del home y `seed_demo` (`--partidas`, `--reset`).
- **Importador** `importar_bautizos` (ver README) con pruebas; carga de la muestra 1929-1930: 74 partidas.
- Pruebas: RUT, nombres, alcance por parroquia, redirección de anónimos a login, bloqueo de axes,
  auditoría inmutable, seed, importador (incluida la línea de continuación de la fila 3).

**Decisiones**
1. **`folio` opcional** (nullable/blank) porque los libros reales no siempre lo indican; la unicidad pasa de
   `(libro, folio, numero_partida)` a **`(libro, numero_partida)`** (el número de partida es correlativo por
   libro). Actualizado en `ESPECIFICACIONES_TECNICAS.md` §4.3.
2. **Estado `BORRADOR` para lo importado:** ningún párroco validó esas transcripciones; `VALIDADA` sería
   falso. Pasan a `VALIDADA` cuando el párroco las revise (Fase 1). Los conteos del home incluyen BORRADOR y
   excluyen ANULADA.
3. **Lo importado se marca `es_demo`** (igual que el seed) para poder limpiarlo con `seed_demo --reset`;
   `creado_por` queda nulo y se audita un `CAMBIO_DATOS` solo con conteos. Una fila con error aborta toda la
   importación (todo o nada).
4. **Marca `es_demo`** agregada a Libro, Persona, Partida, Parroquia y Usuario (la spec solo la preveía en
   `EmisionCertificado`). La parroquia SAS y la diócesis base son datos iniciales (migración), no demo.
5. **Puertos:** nginx publicado en **8080** (libre en el equipo; 80/443 ya estaban ocupados). PostgreSQL no se
   expone al host.
6. **Login requerido por defecto también para el admin:** las rutas no públicas redirigen a `/login/`; el
   admin se alcanza con la misma sesión (y `axes` protege un único formulario). `Libro 1` queda reservado para
   el libro histórico; el seed numera desde el 2.
7. El rol *Administrador del sistema* no recibe ningún permiso sobre datos sacramentales; el `admin` demo no
   es superusuario ni tiene parroquias. `visibles_para` no hace excepciones para superusuarios.
8. Dependencias: solo las de §1 (`pytest-django`, `factory-boy`, `ruff`, `pip-audit`, `bandit`, `django-otp`,
   `qrcode` incluidas); sin Whitenoise, estáticos servidos por nginx.

**Pendiente**
- Sprint 3 (búsqueda, ficha, auditoría de búsquedas y límite por minuto), Sprint 4 (certificados, páginas de
  error propias, matriz rol × URL, ZAP baseline).
- `nginx/prod.conf` (TLS) sin probar: faltan dominio y certificados. Revisar `REVOKE` con un rol de BD distinto
  del dueño en el despliegue real.
- `django-otp` instalado pero sin exigir 2FA (Fase 1); `debe_cambiar_clave` aún sin flujo de cambio de clave.
- Las partidas importadas deben revisarse por el párroco antes de pasar a `VALIDADA`.

---

## 02-12-2026 (tarde) — Identidad visual, Sprints 3 y 4, despliegue y QA

**Qué se hizo**
- **Identidad visual:** login dividido con la fachada de la parroquia, pintura del santo en el home, detalle en
  páginas serenas, cruz en SVG (el carácter Unicode se veía como emoji en algunos sistemas), filete dorado
  `#b08d57` como único acento adicional al burdeos. Imágenes optimizadas a WebP (19–84 KB).
- **Sprint 3:** buscador por sacramento (`apps/sacramentos/busqueda.py`), ficha, límite de 30 búsquedas por
  minuto por usuario, auditoría de `BUSQUEDA`, `VER_FICHA` y `ACCESO_DENEGADO`.
- **Sprint 4:** app `certificados` (emisión con folio `COD-AAAA-NNNNNN`, copia inmutable del contenido,
  hash SHA-256), hoja A4 con marca de agua de demostración, páginas 400/403/404/500 propias, matriz rol × URL.
- **Despliegue:** `docker-compose.prod.yml`, `nginx/cloudflare.conf`, `scripts/publicar_demo.sh` y
  `scripts/generar_env_prod.sh`. Verificado localmente en modo producción (ver `DESPLIEGUE.md`).
- **Documentación:** `DESPLIEGUE.md` y `QA.md` nuevos.

**Decisiones**
1. **Las respuestas de error se devuelven, no se lanzan** (`apps/core/respuestas.py`). Con
   `ATOMIC_REQUESTS=True`, lanzar `Http404`/`PermissionDenied` revierte la transacción y el evento de
   auditoría de la denegación se perdería. Hay una prueba que lo cubre.
2. **Denegación = 404** para fichas y certificados ajenos (no 403), para no confirmar que existen; para
   vistas sin permiso de rol sí es 403.
3. **El límite de búsquedas se calcula sobre la propia auditoría** (consulta a BD): consistente entre los
   3 workers de gunicorn sin agregar infraestructura (Redis). Revisable en Fase 1.
4. **Búsqueda por nombre:** cada palabra debe coincidir exacta (contenido) o aproximada (trigramas por
   palabra, desde 4 letras). La primera versión comparaba contra el nombre completo y no toleraba
   errores de tipeo en un apellido de un nombre largo.
5. **Motivo de emisión: lista cerrada**, sin texto libre, para no guardar datos personales en la emisión.
6. **Lo emitido no cambia aunque la partida se corrija:** el certificado se arma desde la copia guardada.
7. **Imágenes:** el titular indicó que las obtuvo de la web. Reemplazar por fotos propias de la parroquia
   (o con permiso) antes de presentar como producto; el repositorio es público por ahora.
8. **Público y gratuito:** túnel rápido de Cloudflare para demo/QA; no se recomienda ningún hosting gratuito
   permanente (ver `DESPLIEGUE.md` §3).

**Verificado**
- 194 pruebas en verde, `ruff`, `bandit` y `pip-audit` limpios, `check --deploy` sin observaciones.
- Producción en local: `DEBUG` apagado, redirección a HTTPS sin la cabecera de proxy, HSTS/CSP/`X-Frame-Options`/
  cookies `Secure`, login, búsqueda, emisión, 404 propio, anónimo redirigido al login.

**No verificado / pendiente**
- **No se levantó el túnel público** (no se creó ninguna URL en internet).
- Escaneo OWASP ZAP baseline; impresión real en Chrome/Firefox (A4/Carta); capturas visuales de ficha y
  certificado se tomaron con `file://`, por lo que los íconos de Bootstrap no aparecen en ellas (las fuentes se
  sirven bien por HTTP).
- `nginx/prod.conf` (TLS propio) y el `REVOKE` con rol distinto del dueño siguen sin probar.
- 2FA y flujo de cambio de contraseña (Fase 1). Ver deuda técnica en `QA.md` §4.

---

## 02-12-2026 (noche) — URL pública en línea: https://registro.parroquiasanalberto.info

**Qué se hizo**
- Dominio `parroquiasanalberto.info` (registrado hoy en DonDominio) delegado a Cloudflare (plan gratuito).
- Túnel nombrado `parroquiapp` de Cloudflare, ruta publicada `registro.parroquiasanalberto.info` → `http://nginx:80`.
  La app corre con `docker-compose.prod.yml` (modo producción) en el equipo del titular, con el servicio `tunel-fijo`.

**Verificado a través de la URL pública**
- HTTPS válido (HTTP/2), `HSTS`, `CSP`, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, COOP, cookies `Secure`/`HttpOnly`.
- HTTP redirige a HTTPS (301). Un `Host` ajeno responde 400.
- Login como `secretaria_sas`, home con conteos, búsqueda, ficha y emisión de certificado con marca "SIN VALIDEZ".
- La IP registrada en la auditoría es la del visitante (no la interna de Docker): `CF-Connecting-IP` llega bien a Django.

**Observaciones**
- El token del túnel se compartió en el chat por error. Corresponde regenerarlo (Cloudflare → túnel → *Rotate token*)
  y pegar el nuevo solo en `.env.prod`. **Pendiente.**
- La base de demo ya tiene 2 certificados de prueba emitidos durante las verificaciones (los folios siguen desde el 000003).
- La disponibilidad depende de que el equipo del titular esté encendido y Docker corriendo (`restart: unless-stopped`
  reinicia los contenedores al arrancar Docker). Para estar siempre arriba, pasar al VPS (`DESPLIEGUE.md` §3).
- Whois Privacy del dominio estaba desactivado en DonDominio. **Pendiente** activarlo si es gratuito.

---

## 02-12-2026 (noche) — Corrección: sesión vencida durante una búsqueda parcial (HTMX)

**Síntoma (reportado por el titular):** tras vencer/invalidarse la sesión, el buscador dejaba la navbar y la
página en pantalla, pero el login aparecía **dentro** del panel de resultados.

**Causa:** el middleware de login obligatorio respondía 302 al login también a las peticiones parciales de HTMX;
HTMX sigue la redirección y pega el HTML del login en el panel (`#panel`).

**Corrección:** si la petición trae `HX-Request` y no hay sesión, se responde 200 vacío con cabecera `HX-Redirect`
(navegación completa a `/login/?next=…`). Las navegaciones normales siguen con 302.

**Hallazgo relacionado (mismo origen):** HTMX 2 no pinta las respuestas 4xx. El aviso de límite de búsquedas
(429) no se habría visto en el panel. Para HTMX ahora se devuelve 200 con el aviso; sin HTMX sigue en 429.

**Pruebas:** 4 nuevas (198 en total). Verificado en la URL pública.
**Lección:** toda respuesta que el cliente deba *mostrar* a una petición HTMX debe ser 2xx, y toda redirección
debe ser `HX-Redirect`. Aplicar a cualquier vista nueva que se consuma con HTMX.

---

## 02-12-2026 (madrugada) — Inicio con lectura del día y estadísticas, sección Añadir y carga desde Excel

**Pedido del titular:** reemplazar el texto vacío del inicio por la lectura del día y «registros añadidos» (total, por
mes y por semana); una pantalla para agregar registros y cargar datos masivos desde Excel; el menú debe sumar
«Añadir» sin cambiar lo que ya estaba, claro para personas de 40 a 50 años.

**Qué se hizo**
- **Inicio:** fecha, título litúrgico, santo, evangelio destacado y lecturas/salmo/reflexión desplegables
  (app `liturgia`, feed de Evangelizo.org). Debajo, «Registros añadidos en total / por mes / por semana» con
  gráficos SVG (compatibles con la CSP). Acotado al alcance del usuario.
- **Menú:** las tres consultas intactas; separador fino y botón dorado **Añadir** (solo con permiso de crear).
- **Añadir:** pantalla con tarjetas grandes; formularios de bautizo, confirmación y matrimonio por secciones,
  con «(opcional)» explícito, letra más grande y errores claros. Todo entra como **borrador**.
- **Excel (solo bautizos):** plantilla descargable → subir → vista previa → confirmar. Todo o nada.
- **Estáticos con huella** en producción y sin caché en desarrollo (los cambios no se veían por la caché de 1 h).

**Decisiones**
1. **Fuente de la lectura:** `feed.evangelizo.org` (XML, español). Se guarda una copia por día; un fallo no rompe
   el inicio. **Términos de reutilización no confirmados** (ver `QA.md` §4); se muestra «Textos: Evangelizo.org».
2. **«Versículo»:** se interpretó como el evangelio del día con su cita bíblica, mostrando sus primeras frases
   destacadas. No hay un «versículo del día» suelto en la fuente.
3. **«Registros añadidos» = fecha de ingreso al sistema** (`creado_en`), no la fecha del sacramento. Para que los
   gráficos de la demo tengan forma, las fechas de ingreso de las partidas sintéticas se reparten en el último año
   (`dispersar_fechas_demo`); lo cargado desde la planilla real conserva su fecha verdadera.
4. **Un solo botón «Añadir»** en el menú, que lleva a una pantalla con las opciones; así el menú no crece.
5. **Excel con vista previa y confirmación**, y bloqueo total si hay errores: evita cargas a medias en libros
   que son registros históricos.
6. **Seguridad del Excel:** solo `.xlsx` (no `.xlsm`), 2 MB, 2.000 filas, revisión del ZIP antes de abrir
   (bomba de descompresión, macros), `defusedxml` (entidades XML), fórmulas no se ejecutan, texto sin caracteres
   de control. La carga solo la ve quien la subió y se vacía al aplicar o cancelar.
7. **Dependencias nuevas:** `openpyxl` (+`et-xmlfile`) para leer/escribir .xlsx y `defusedxml` para leerlo
   de forma segura; ambas con hash en `requirements.txt`.
8. `limpiar_texto` trataba el número 0 como vacío: corregido (lo detectó una prueba).

**Verificado**
- 335 pruebas en verde, `ruff`, `bandit` y `pip-audit` limpios.
- Excel con la tabla real de 74 bautizos: 74 filas leídas, 74 nuevas; con dos errores indica las filas de Excel exactas.
- Público: inicio con lectura y gráficos, las pantallas de Añadir, plantilla, subida y cancelación; un registro de
  prueba por formulario (borrado después).

**Pendiente**
- Confirmaciones y matrimonios por Excel; pantalla del párroco para validar borradores.
- Confirmar con Evangelizo.org las condiciones de reutilización de sus textos.
- Probar en navegadores de personas reales (tamaños de letra y flujo) antes de mostrarlo a la parroquia.

---

## 02-12-2026 (mañana) — Sección «Información importante» (café y soga) con toggles y enlaces recomendados

**Pedido del titular:** una sección de anexos / información importante con el estilo de es.aleteia.org
(«Oración del día»), todo con toggles, sin «leer más», en un café de hábito/soga de monje en vez del burdeos;
vatican.va y Aleteia como páginas recomendadas.

**Qué se hizo**
- Botón **Info** en el menú (abajo, sobre «Salir»), visible para todos los perfiles; al estar activo se pinta café.
- Pantalla `/informacion/`: tarjeta «Hoy celebramos a…» + panel con la fecha y 4 toggles
  (Fiesta del día, Meditación del día, Evangelio del día, Oraciones del día). «Enlaces recomendados»
  (vatican.va y es.aleteia.org) y «Documentos de referencia en vatican.va» (Código de Derecho Canónico y Catecismo).
- Paleta propia de la sección: `--cafe #6b4a2e`, `--cafe-oscuro #47301e`, `--soga #b39a6c`, `--crema #f6efe3`;
  la soga es un separador de rayas diagonales hecho solo con CSS. El resto de la app conserva el burdeos.

**Decisiones**
1. **No se copia contenido de Aleteia.** Se toma su *estilo* (estructura y jerarquía), y Aleteia queda como enlace
   recomendado. Los textos vienen de Evangelizo.org (evangelio, meditación, santos), como en el inicio.
2. **«Fiesta del día»** muestra los santos y beatos del día: el campo «fiesta» del proveedor llega vacío (probado
   para el 2 y el 8 de diciembre). El destacado es el santo principal que informa el proveedor
   (hoy «San Habacuc (A.T.)»); Aleteia destaca a Santa Bibiana, que sí figura en la lista.
3. **«Oraciones del día»:** el proveedor no las ofrece; se incluyeron oraciones tradicionales de uso común
   (Padre nuestro, Ave María, Gloria, Ángelus, Salve). Verificar la redacción con el párroco.
4. **Toggles con `<details>`** (sin JavaScript); el atributo `name` los hace excluyentes en navegadores recientes.
5. Los santos se piden aparte de la lectura y solo al abrir esta pantalla; se guardan con la lectura del día.
6. Enlaces externos con `target="_blank" rel="noopener noreferrer"`. Todas las URL de vatican.va se verificaron (HTTP 200);
   la del Catecismo era `archive/catechism_sp/index_sp.html` (la primera que probé daba 404).
7. Sin imagen del santo: no se enlazan imágenes de terceros (CSP `img-src 'self'` y derechos de autor).

**Verificado:** 357 pruebas en verde; `ruff`, `bandit` limpios. Se corrigió que, con un toggle abierto, la tarjeta
café se estiraba como bloque vacío (ahora tiene tamaño propio y queda fija a la vista).

---

## 02-12-2026 (tarde) — Atención a público: búsqueda tipo Excel, edición, Añadir con recuento y carga masiva en los tres sacramentos

**Pedido del titular:** pensar el sistema para atención a público. `/anadir` con solo las tres opciones y un
recuento; dentro de cada opción un botón «Agregar masivo» a la carga de Excel; abajo, los últimos registros
por tipo editables como una vista Excel; botón EDITAR en cada partida (todo menos el RUT); más filtros en la búsqueda
(parroquia, presbítero…) y resultados tipo Excel con RUT parcial para seleccionar y mostrarle a la persona.

**Qué se hizo**
1. **Búsqueda:** filtros siempre visibles (parroquia si hay varias, presbítero, libro, partida, padres solo en bautizos,
   años); resultados en tabla ordenable por columna con RUT parcial; al hacer clic en una fila se destaca y se
   muestra un panel grande (nombre, fecha, padres, presbítero, RUT parcial) para enseñárselo a quien consulta.
2. **Editar:** `/partida/<id>/editar/`. No se pueden modificar el RUT, la parroquia ni el libro. Historial de cambios
   (quién, cuándo, valor anterior) que solo se agrega.
3. **Añadir:** tres tarjetas con total y de la semana; debajo, pestañas con los últimos 10 de cada tipo y edición en
   la fila (HTMX).
4. **Carga masiva** ahora para bautizos, confirmaciones y matrimonios (plantilla propia de cada uno); botón
   «Agregar masivo (Excel)» arriba de cada formulario.

**Decisiones**
1. **Un dato que acote:** la búsqueda exige nombre o RUT, o presbítero (≥3 letras), o padres (≥3), o libro + partida;
   año/parroquia/libro solos no bastan. Evita volcar listados completos (A06) y mantiene el límite de 30 por minuto.
2. **RUT parcial = primeros 2 dígitos y dígito verificador** (`12.***.***-5`) en tablas y en el panel; el RUT completo
   solo está en la ficha. La tabla no contiene el RUT entero en el HTML.
3. **Quién edita:** párroco y secretaría, cualquier partida de su alcance; digitador, solo sus propios borradores
   (permiso `change_*` nuevo, migración `cuentas.0005`). Si quien corrige no puede validar, una partida *validada*
   vuelve a *borrador*: una corrección debe ser revisada por el párroco.
4. **Ubicación fija:** parroquia y libro no se editan (moverían la partida de alcance); el número de partida y el folio sí,
   con control de repetidos. Cambiar el nombre de una persona con otros sacramentos (mismo RUT) lo cambia en todos; se avisa.
5. **Padres del bautizo:** viven en la partida (`nombre_padre/madre`, fuente de verdad) y como filas de Participante;
   la edición mantiene ambos iguales (un error mío inicial duplicaba los cambios).
6. **Auditoría de la edición:** solo los *nombres* de los campos modificados; los valores quedan en el historial.
7. **Los avisos de las filas editables llegan con 200** (HTMX no pinta respuestas 4xx), y la sesión vencida redirige a página completa.
8. **Persona en las cargas:** se reutiliza si el RUT existe; sin RUT se crea una nueva (puede duplicar). Pendiente una herramienta de unión.
9. **Sin `|safe`:** las ayudas de las columnas del Excel son texto plano.

**Verificado:** 494 pruebas en verde; `ruff` y `bandit` limpios; capturas de la tabla, el panel de selección, la fila en edición y el botón masivo.
**Pendiente:** validación del párroco, «modo público» más estricto para el monitor, unión de personas duplicadas, mover partidas de libro.

---

## 02-12-2026 (noche) — Validación por el párroco

**Detectado por el titular:** la cuenta del párroco decía «queda como borrador hasta que el párroco lo valide», pero no tenía
cómo validar. Faltaba la pieza central del flujo.

**Qué se hizo**
- Menú **Validar** (solo con el permiso `validar_partida`, o sea el párroco) con insignia de pendientes; aviso en el inicio.
- **Cola** de borradores de su parroquia (filtro por sacramento, orden de ingreso, 25 por página, RUT parcial).
- **Revisión** de cada registro con toda la información para decidir: datos completos (RUT entero), quién y cuándo lo ingresó,
  origen (planilla / formulario), texto original transcrito, historial y otros sacramentos de la persona.
- Acciones: **Validar** (el check), **Rechazar** con motivo obligatorio (anula) y **Validar varios** con casilla de confirmación.
  Tras cada acción pasa al siguiente pendiente. Se guarda `validada_por` y `validada_en`; todo queda en el historial.

**Decisiones**
1. Solo el párroco valida y rechaza; secretaría y digitador reciben 403 (y queda registrado el intento).
2. Rechazar = anular (sale de búsquedas, conteos y certificados) con el motivo en el historial; no se borra nada.
3. **Validar varios** exige marcar «Confirmo que revisé los registros»: la validación masiva sin revisar anularía su sentido.
4. Una corrección hecha por quien no es el párroco devuelve la partida a borrador y **borra quién la validó** (ya no es lo que él revisó).
5. **Certificados:** `CERTIFICADOS_EXIGEN_VALIDACION` (por defecto `True` cuando `MODO_DEMO=False`). En la demo se siguen
   emitiendo certificados de borradores con la advertencia; con datos reales solo se certifica lo validado.
6. Auditoría de la validación: acción y sacramento, sin datos personales.

**Errores encontrados por las pruebas y corregidos**
- Las plantillas pedían `usuario.username` de registros **sin usuario** (cargas y datos iniciales): error 500 en la cola, en la
  revisión, en el historial y en el certificado. Ahora se usa `Usuario.nombre_visible` y el valor «No consta».
- La ficha mostraba los padres solo desde las filas de participantes; ahora respalda con `nombre_padre/nombre_madre`.

**Verificado:** 539 pruebas en verde (47 nuevas); `ruff` y `bandit` limpios.

---

## 02-12-2026 (noche) — Retratos de San Alberto: ocho imágenes, dos visibles y rotación cada 3 minutos

**Pedido del titular:** quedarse con la idea de las dos imágenes de abajo y rotarlas entre ocho (las 6 nuevas más las 2 actuales),
mostrando solo dos y cambiándolas al azar cada 3 minutos.

**Qué se hizo**
- Ocho retratos recortados a una proporción común (4:5) en `static/img/parroquia/retratos/` (WebP, 7–41 KB cada uno).
  Se recortaron las franjas con textos o marcas de otros sitios (leyendas, marca de agua, logos). Se retiró el afiche grande.
- El servidor sortea dos al cargar la página (sin JavaScript igual se ven dos); `static/js/retratos.js` las cambia cada 3 minutos
  por otras dos distintas entre sí y de las que se ven, con precarga y desvanecido; respeta «reducir movimiento» y no cambia
  con la pestaña en segundo plano. El popup con la reseña se mantiene.

**Error evitado por las pruebas:** con el formato numérico chileno el intervalo se escribía `180.000` y el script lo leía como
180 ms (cambios cinco veces por segundo). Se corrigió con `|unlocalize` y el script impone un mínimo de 30 s.

**Verificado:** 546 pruebas; la rotación se comprobó en un navegador real (par inicial y par posterior distintos).

**Derechos de las imágenes:** provienen de la web (estampas devocionales, una ilustración con el escudo del Carmelo, pinturas).
No se verificó su autoría ni licencia, ni que cada una represente a San Alberto. Reemplazar por imágenes propias o con permiso antes de uso oficial.

---

## 02-12-2026 (noche) — Corrección: afiche fijo y solo las miniaturas rotan; ajustes para celular

**Malentendido corregido:** el titular quería conservar la vista con el afiche de San Alberto de Trapani **fijo arriba** y las
**dos miniaturas de abajo** como las únicas que rotan entre las ocho. Se había quitado el afiche y rotaban las dos imágenes principales.
Se restauró el afiche (sin la franja del logo) y el script rota solo `img.retrato` (las miniaturas); el afiche no lleva esa clase.

**Celular (reportado con capturas de un iPhone):**
- El pie del certificado (firma y folio/emisión) se encimaba: ahora, en pantallas angostas, va en columna y la hoja usa menos relleno.
- La tarjeta «Confirmaciones» partía la palabra («Confirmacion / es»): en celular las etiquetas de cifras usan letra más chica,
  sin cortar palabras, y menos relleno.

**Verificado:** 549 pruebas; capturas a 390 px del certificado y de las tarjetas.

---

## 02-12-2026 (noche) — Clima y ubicación de la parroquia en el inicio

**Pedido del titular:** en el espacio en blanco bajo las imágenes, un visor de la temperatura (con ícono: soleado, nublado…) y la
ubicación (comuna - región de Chile); indicar de qué página se extrae.

**Qué se hizo**
- App `clima`: temperatura actual, sensación, estado e ícono (código WMO → texto en español y ícono de Bootstrap Icons, de día y de noche).
- Cuadro bajo las imágenes en PC y línea compacta sobre la fecha en celular. Se muestra «Comuna - Región» y la atribución «Open-Meteo.com».
- `Parroquia` suma `region`, `latitud` y `longitud`; comando `configurar_clima` (geocodifica la comuna y guarda las coordenadas).

**Fuente usada: Open-Meteo.com** (API de pronóstico y geocodificación; gratuita, sin clave ni registro; datos CC BY 4.0, exige atribución).
Se eligió por no requerir clave y porque solo recibe coordenadas.

**Decisiones**
1. **«Geolocalización» = ubicación de la parroquia, no del visitante.** Pedir la ubicación al navegador requeriría permiso y enviar las
   coordenadas de cada persona a un tercero; aquí solo sale la ubicación fija de la parroquia. Cada usuario ve el clima de su primera parroquia con ubicación.
2. **Comuna: Recoleta, Región Metropolitana**, según un directorio público (GCatholic). **Confirmada por el titular** (la demo es para esa parroquia).
3. Caché de 30 minutos y 5 minutos sin reintentar tras un fallo; si falla, el cuadro simplemente no aparece.
4. Respuesta JSON validada (tipos y rangos); HTTPS obligatorio; sin datos personales en la consulta.

**Límites a considerar**
- El plan gratuito de Open-Meteo es para uso **no comercial**; si el producto pasa a ser comercial, hay que contratar su plan o cambiar de proveedor.
- Son datos de modelo meteorológico (grilla), no de una estación en la comuna.

**Verificado:** 578 pruebas; capturas en PC y a 390 px.

---

## 02-12-2026 (noche) — Nueva imagen principal de San Alberto

**Pedido del titular:** reemplazar la imagen estática de arriba por otra (banner con el santo y su nombre en azul) y confirmar que la demo es para Recoleta.

**Qué se hizo**
- Se recortó del banner solo la pintura del santo (sin el panel azul con texto ni el escudo) a la proporción del espacio, y se le puso como leyenda, con la tipografía de la app,
  «San Alberto de Sicilia · 7 de agosto» sobre un degradado oscuro. El afiche anterior (con marca del colegio Carmelitas) se retiró del repositorio.
- **La nueva imagen principal es la misma pintura** que una de las ocho miniaturas (el carmelita con crucifijo): se sacó de la rotación para no repetirla.
  Quedan **siete** miniaturas rotativas, de las que se muestran dos a la vez cada 3 minutos.
- Ubicación del clima confirmada: Recoleta, Región Metropolitana.

**Pendiente:** las imágenes provienen de la web; verificar autoría o reemplazar por fotos propias antes de uso oficial.

---

## 02-12-2026 (noche) — Ingreso con clima y liturgia, y protección de las sesiones

**Pedido del titular:** quitar la frase «Custodiando la memoria sacramental…» del ingreso y dejar la temperatura y la información eclesial del día;
cuidar las sesiones para que los cambios no queden «dentro», no haya errores y se sepa desde qué punto se ingresa información.
*(El segundo punto era ambiguo; esta es la interpretación aplicada, a confirmar.)*

**Qué se hizo**
1. **Ingreso:** sin la frase; muestra fecha, temperatura con ícono, «Comuna - Región» y el día litúrgico (santo y cita del evangelio). Son datos públicos de la
   parroquia `PARROQUIA_PUBLICA_CODIGO` (SAS), vienen de caché y **no crean ni usan sesión**: dos visitantes ven lo mismo.
2. **Nada se guarda en el navegador:** todas las páginas dinámicas salen con `Cache-Control: no-store` y `Vary: Cookie`
   (`SinCacheMiddleware`). Tras cerrar sesión, «atrás» no muestra datos de la sesión anterior ni una copia vieja con un cambio ya hecho.
3. **Aviso de vencimiento y renovación mientras se trabaja** (`static/js/sesion.js`): con actividad (teclas, clics, desplazamiento) la sesión se renueva
   cada 5 minutos como máximo (`POST /sesion/mantener/`, 204); sin actividad avisa 2 minutos antes con cuenta regresiva y «Seguir conectado»;
   si venció, lo dice y ofrece ingresar de nuevo. Una pantalla abandonada **sigue venciendo a los 15 minutos** (no se debilitó la seguridad).
4. **Punto de ingreso:** los ingresos (y los intentos fallidos) guardan en la auditoría país, ciudad, región (cabeceras `CF-*`), dispositivo y IP.
   El inicio muestra «Ingresó desde … · Ingreso anterior …» con IP parcial, para reconocer accesos que no fueron propios.

**Decisiones**
- Las cabeceras `CF-*` solo son confiables mientras nginx no sea alcanzable sin pasar por Cloudflare (hoy lo es: el puerto está en 127.0.0.1). Se limpian y acotan igual.
- La ciudad requiere activar «Add visitor location headers» en Cloudflare; sin eso solo llega el país.
- No se guarda el User-Agent completo en el detalle, solo «sistema · navegador».

**Verificado:** 614 pruebas; el aviso se comprobó en un navegador real con una sesión simulada de 60 s.
**Por confirmar con el titular:** si «dashboard público» se refería a la pantalla de ingreso (así se aplicó) o a otro tablero.
- Validación: barra fija con botón verde grande «Validar los N seleccionados» (activo al marcar), confirmación al pulsar; el origen del ingreso se muestra solo en desarrollo.
- Carrusel: se retiró el retrato 8 (queda en seis imágenes).
- Búsqueda: confirmación filtra por «Padrino o madrina» y matrimonio por «Testigo» (se acotan con ese dato).
- Búsqueda: «Año desde/hasta» pasó a «Desde/Hasta (fecha)» con calendario del navegador (type=date).
