# Parroquiapp — Especificaciones Técnicas (Fase 0)

> **Estado 02-12-2026:** Sprints 0 a 4 implementados (194 pruebas en verde). Pendiente: QA manual y
> escaneo ZAP ([`QA.md`](QA.md)). Despliegue: [`DESPLIEGUE.md`](DESPLIEGUE.md).

> Documento de ejecución. Las decisiones de arquitectura ya están tomadas en
> [`planProyecto.md`](planProyecto.md); aquí se define **qué construir y cómo**, sprint por sprint.
> Quien implemente no debe cambiar el stack, el modelo de datos ni los controles de seguridad
> sin registrarlo antes en [`bitacora.md`](bitacora.md).

---

## 1. Stack y versiones

| Componente | Versión | Nota |
| --- | --- | --- |
| Python | 3.13 | |
| Django | 5.2.x (LTS) | Soporte hasta abril 2028 |
| PostgreSQL | 17 | Extensiones `pg_trgm`, `unaccent` |
| psycopg | 3.x (`psycopg[binary]`) | |
| Gunicorn | última estable | |
| Nginx | 1.27 (alpine) | TLS, cabeceras, estáticos |
| Bootstrap | 5.3 | Servido localmente (sin CDN, por CSP) |
| HTMX | 2.x | Servido localmente |
| `argon2-cffi` | última | Hasher principal |
| `django-axes` | última | Bloqueo por intentos fallidos |
| `django-csp` | 4.x | Content-Security-Policy |
| `django-environ` | última | Variables de entorno |
| `django-otp` + `qrcode` | última | 2FA — se instala en Sprint 1, se exige en Fase 1 |
| `pytest`, `pytest-django`, `factory-boy` | última | Pruebas |
| `ruff`, `pip-audit`, `bandit` | última | Calidad y seguridad |

Todas las dependencias se **fijan con versión exacta** en `requirements.txt` (generado con `pip-compile` desde `requirements.in`).

---

## 2. Estructura del repositorio

```
parroquiapp_cl/
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── dev.py
│   │   └── prod.py
│   ├── urls.py
│   └── wsgi.py
├── apps/
│   ├── core/           → mixins de permisos, scoping por parroquia, utilidades (RUT, normalización)
│   ├── cuentas/        → Usuario personalizado, roles, login/logout, perfil
│   ├── territorial/    → Diocesis, Parroquia
│   ├── sacramentos/    → Libro, Persona, Partida*, Participante, NotaMarginal, búsqueda, ficha
│   ├── certificados/   → EmisionCertificado, vista de impresión
│   └── auditoria/      → EventoAuditoria (append-only), middleware/señales
├── templates/
│   ├── base.html             → layout con navbar vertical
│   ├── base_auth.html        → layout de login
│   ├── cuentas/
│   ├── sacramentos/
│   └── certificados/
├── static/ (css, js: bootstrap, htmx, img)
├── nginx/default.conf
├── tests/
├── docs/
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── README.md
```

**Usuario personalizado desde el primer commit** (`AUTH_USER_MODEL = "cuentas.Usuario"`). Cambiarlo después es muy costoso.

---

## 3. Roles y permisos

Implementados como **Grupos de Django** + permisos de modelo, más un **alcance por parroquia**.

| Permiso / acción | Admin sistema | Párroco | Secretaría | Digitador |
| --- | :---: | :---: | :---: | :---: |
| Gestionar usuarios y parroquias (admin Django) | ✅ | ❌ | ❌ | ❌ |
| Buscar partidas | ❌ | ✅ | ✅ | ✅ |
| Ver ficha completa | ❌ | ✅ | ✅ | ✅ |
| Imprimir / emitir certificado | ❌ | ✅ | ✅ | ❌ |
| Crear partida (Fase 1) | ❌ | ✅ | ✅ | ✅ |
| Validar partida (Fase 1) | ❌ | ✅ | ❌ | ❌ |
| Ver bitácora de auditoría | ✅ | ✅ (su parroquia) | ❌ | ❌ |

> El **administrador del sistema no ve datos sacramentales** (separación de funciones): administra
> cuentas, no consulta personas.

**Alcance por parroquia** — regla única, implementada una vez en `apps/core`:

```python
# apps/core/scoping.py
class ParroquiaScopedQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        return self.filter(libro__parroquia__in=usuario.parroquias.all())
```

- **Toda** vista que lista u obtiene partidas usa `Partida.objects.visibles_para(request.user)`.
  Nunca `Partida.objects.get(pk=...)` directo.
- Obtener una partida fuera del alcance responde **404** (no 403, para no confirmar existencia) y registra
  un evento `ACCESO_DENEGADO`.
- Las URLs de ficha usan **UUID**, no ids secuenciales.

---

## 4. Modelo de datos

Todas las tablas llevan `id` UUID (`uuid7` si está disponible, si no `uuid4`), `creado_en`, `creado_por`, `actualizado_en`.

### 4.1 Territorial

```
Diocesis:   nombre, codigo (único)
Parroquia:  diocesis(FK), nombre, codigo (único), comuna, direccion, parroco_actual(texto), activa
```

### 4.2 Cuentas

```
Usuario(AbstractUser):  rut (opcional, único), parroquias (M2M Parroquia), debe_cambiar_clave(bool)
```

### 4.3 Sacramentos

```
Libro:      parroquia(FK), tipo_sacramento(BAUTISMO|CONFIRMACION|MATRIMONIO),
            numero, anio_inicio, anio_fin, observaciones
            unique(parroquia, tipo_sacramento, numero)

Persona:    nombres, apellido_paterno, apellido_materno,
            rut (opcional, normalizado "12345678-K", validado), fecha_nacimiento (opcional),
            lugar_nacimiento, sexo, nombre_normalizado (minúsculas, sin tildes; índice trigram)

Partida (base abstracta concreta con tipo):
            libro(FK), folio (opcional: null/blank), numero_partida, fecha_sacramento,
            ministro, persona(FK) — sujeto principal (bautizado / confirmado),
            texto_transcrito (opcional), estado (BORRADOR|VALIDADA|ANULADA),
            unique(libro, numero_partida)   -- el número de partida es correlativo por libro

PartidaBautismo(Partida):     fecha_nacimiento, lugar_nacimiento, nombre_padre, nombre_madre
PartidaConfirmacion(Partida): obispo, parroquia_bautismo_declarada
PartidaMatrimonio(Partida):   contrayente_1(FK Persona), contrayente_2(FK Persona)
                              (persona = contrayente_1 para búsquedas uniformes)

Participante: partida(FK), persona(FK opcional), nombre_texto, rol
              (PADRE|MADRE|PADRINO|MADRINA|TESTIGO|ABUELO_PATERNO|…)

NotaMarginal: partida(FK), fecha, texto, tipo (CONFIRMACION|MATRIMONIO|NULIDAD|RECTIFICACION|OTRA),
              partida_relacionada(FK opcional)
```

> Ajuste 02-12-2026: los libros reales no siempre indican el folio, por lo que `folio` es opcional y la
> unicidad pasa a `(libro, numero_partida)`. Ver [`bitacora.md`](bitacora.md).

Implementación recomendada: **herencia multitabla** de Django (`Partida` concreta + hijas). Permite una
búsqueda unificada sobre `Partida` y campos propios por sacramento.

### 4.4 Certificados y auditoría

```
EmisionCertificado: partida(FK), folio_emision (único, "SAS-2026-000123"),
                    emitido_por(FK Usuario), emitido_en, motivo (texto corto),
                    hash_contenido (SHA-256 del contenido renderizado), es_demo(bool=True)

EventoAuditoria:    usuario(FK, null), tipo (LOGIN_OK|LOGIN_FALLIDO|LOGOUT|BUSQUEDA|VER_FICHA|
                    IMPRIMIR|ACCESO_DENEGADO|CAMBIO_DATOS), objeto_tipo, objeto_id,
                    detalle (JSON — p. ej. términos buscados), ip, user_agent, creado_en
```

**EventoAuditoria es append-only:**
- El modelo sobrescribe `save()` para impedir updates y `delete()` para impedirlo.
- Sin permisos de cambio/borrado en el admin.
- En `prod`, el usuario de base de datos de la app **no tiene `UPDATE`/`DELETE`** sobre esa tabla
  (migración con `RunSQL` que hace `REVOKE`).

### 4.5 Índices

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
-- GIN trigram sobre Persona.nombre_normalizado
-- btree sobre Persona.rut, Partida.fecha_sacramento, Libro(parroquia, tipo_sacramento)
```

`nombre_normalizado` se calcula en `save()` (minúsculas + `unicodedata` sin tildes) para no depender de
`unaccent` en el índice.

---

## 5. Seguridad — matriz OWASP

Referencia: **OWASP Top 10 2025**. Meta de verificación: **ASVS nivel 2**.

| OWASP | Riesgo en este proyecto | Control obligatorio (Fase 0) |
| --- | --- | --- |
| **A01 Broken Access Control** | Ver partidas de otra parroquia; IDOR por URL | `visibles_para()` en toda consulta; UUID en URLs; `LoginRequiredMixin` + `PermissionRequiredMixin` en **todas** las vistas (por defecto deny: middleware que exige login salvo whitelist); tests de IDOR por rol |
| **A02 Security Misconfiguration** | `DEBUG` activo, admin expuesto, cabeceras ausentes | `check --deploy` limpio; admin en ruta no obvia (`/gestion-<env>/`); `SECURE_*` completos (ver 5.1); páginas 404/500 propias sin trazas |
| **A03 Software Supply Chain Failures** | Dependencia comprometida o vulnerable | Versiones fijadas con hash (`pip-compile --generate-hashes`); `pip-audit` en CI; Bootstrap/HTMX locales, sin CDN; imagen base oficial `python:3.13-slim` |
| **A04 Cryptographic Failures** | Datos sensibles en tránsito o en respaldos | HTTPS + HSTS; Argon2; `SECRET_KEY` larga desde `.env`; respaldos cifrados (Fase 1) |
| **A05 Injection** | SQL en el buscador; XSS en nombres transcritos | Solo ORM / parámetros (prohibido `raw()` con f-strings y `extra()`); autoescape de plantillas, prohibido `|safe` y `mark_safe` sobre datos; CSP sin `unsafe-inline` |
| **A06 Insecure Design** | Búsquedas masivas para extraer la base | Resultados paginados (máx. 25), búsqueda exige mínimo 3 caracteres o un RUT; límite de búsquedas por usuario/minuto; cada búsqueda se audita |
| **A07 Authentication Failures** | Fuerza bruta, sesiones eternas, cuentas compartidas | `django-axes` (5 intentos → 15 min); validadores de contraseña (mín. 12); expiración por inactividad 15 min; regenerar sesión al login (Django lo hace); 2FA preparado |
| **A08 Software or Data Integrity Failures** | Partida alterada sin rastro; certificado falsificado | Nada se borra (estado `ANULADA`); cambios auditados con antes/después; `hash_contenido` en emisiones |
| **A09 Logging & Alerting Failures** | No saber quién consultó a quién | `EventoAuditoria` en login, búsqueda, ficha, impresión, denegaciones; logs de aplicación sin datos personales (no loguear RUT ni nombres en `logging`, solo ids) |
| **A10 Mishandling of Exceptional Conditions** | Errores que filtran información o dejan estados a medias | `ATOMIC_REQUESTS = True`; manejadores 400/403/404/500 propios; nunca exponer excepciones al usuario; fallar cerrado en chequeos de permiso |

### 5.1 Settings de seguridad (`prod.py`)

```python
DEBUG = False
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = False          # activar solo con dominio definitivo
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 15 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.Argon2PasswordHasher", ...]
AUTH_PASSWORD_VALIDATORS = [... MinimumLengthValidator(min_length=12) ...]
ATOMIC_REQUESTS = True  # en DATABASES["default"]

CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": ["'self'"],
        "script-src": ["'self'"],
        "style-src": ["'self'"],
        "img-src": ["'self'", "data:"],
        "frame-ancestors": ["'none'"],
        "form-action": ["'self'"],
    }
}
```

Nginx añade `Permissions-Policy: camera=(), microphone=(), geolocation=()` y oculta `server_tokens`.

### 5.2 Datos personales

- Datos de Fase 0: **sintéticos** (ver §7). Prohibido subir datos reales al repositorio.
- `.gitignore` incluye `.env`, `*.sql`, `*.dump`, `data/`, `media/`.
- Las búsquedas guardan los términos en la auditoría (necesario para trazabilidad); esa tabla solo la ve
  el párroco de la parroquia y el administrador.

---

## 6. Mockups Fase 0

Estética sobria: fondo claro, navbar oscura (gris carbón `#1f2329`), acento color vino/burdeos
(`#7a1f2b`) o azul mariano (`#1e3a8a`) — elegir uno y usarlo como variable CSS `--acento`.

### 6.1 Login

```
┌──────────────────────────────────────────────┐
│                                              │
│                    ✝                         │
│        Parroquia San Alberto de Sicilia      │
│        Registro Sacramental                  │
│                                              │
│        ┌──────────────────────────────┐      │
│        │ Usuario                      │      │
│        └──────────────────────────────┘      │
│        ┌──────────────────────────────┐      │
│        │ Contraseña                   │      │
│        └──────────────────────────────┘      │
│        [          Ingresar           ]       │
│                                              │
│   Acceso exclusivo para personal autorizado. │
│   Toda actividad queda registrada.           │
└──────────────────────────────────────────────┘
```

Mensaje de error de login **genérico** ("Usuario o contraseña incorrectos"), nunca indicar cuál falló.

### 6.2 Home + navbar vertical (estilo panel Linux)

```
┌────────┬─────────────────────────────────────────────────┐
│  ✝ SAS │  Parroquia San Alberto de Sicilia   M. Pérez ▾ │
│────────│─────────────────────────────────────────────────│
│ 💧     │                                                 │
│Bautizos│   Bienvenida, María.                            │
│        │                                                 │
│ 🔥     │   Seleccione un registro en el panel izquierdo. │
│Confirm.│                                                 │
│        │   ┌───────────┐ ┌───────────┐ ┌───────────┐     │
│ 💍     │   │ Bautizos  │ │Confirmac. │ │Matrimonios│     │
│Matrim. │   │  1.240    │ │   612     │ │   388     │     │
│        │   └───────────┘ └───────────┘ └───────────┘     │
│        │                                                 │
│────────│                                                 │
│ ⏻ Salir│                                                 │
└────────┴─────────────────────────────────────────────────┘
```

- Navbar fija, ancho ~88 px, ícono arriba y etiqueta corta abajo (como un dock vertical).
- Ítem activo resaltado con `--acento`. Íconos: SVG locales (Bootstrap Icons), no emojis en producción.
- Los conteos solo cuentan partidas visibles para el usuario.

### 6.3 Búsqueda (igual para los tres sacramentos)

```
┌────────┬─────────────────────────────────────────────────┐
│  nav   │  Bautizos › Buscar                              │
│        │                                                 │
│        │  ¿Qué dato recuerda?                            │
│        │  ┌───────────────────────────────────┐ [Buscar] │
│        │  │ nombre, apellido o RUT            │          │
│        │  └───────────────────────────────────┘          │
│        │  ▸ Más filtros: año desde/hasta · parroquia     │
│        │                                                 │
│        │  3 resultados                                   │
│        │  ┌──────────────────────────────────────────┐   │
│        │  │ José Antonio Pérez Soto   12.345.678-5   │   │
│        │  │ Bautizado 14-03-1962 · Libro 12 F.45 N.89│ ›│
│        │  ├──────────────────────────────────────────┤   │
│        │  │ José Pérez Rojas          —              │   │
│        │  │ Bautizado 02-11-1958 · Libro 10 F.12 N.31│ ›│
│        │  └──────────────────────────────────────────┘   │
└────────┴─────────────────────────────────────────────────┘
```

- Búsqueda con HTMX (`hx-get`, `hx-trigger="submit"`), funciona igual sin JS (form GET normal).
- Detección: si el término parece RUT → búsqueda exacta por RUT normalizado; si no → trigram sobre
  `nombre_normalizado` ordenado por similitud.
- Resultados: máximo 25 por página.

### 6.4 Ficha

```
│  Bautizos › José Antonio Pérez Soto                      │
│                                                          │
│  Libro 12 · Folio 45 · Partida N° 89      [🖨 Imprimir]  │
│  ─────────────────────────────────────────────────────   │
│  Bautizado     José Antonio Pérez Soto                   │
│  RUT           12.345.678-5                              │
│  Nacimiento    01-02-1962, Santiago                      │
│  Bautismo      14-03-1962                                │
│  Ministro      Pbro. Juan Morales                        │
│  Padre         Antonio Pérez                             │
│  Madre         Rosa Soto                                 │
│  Padrinos      Luis Soto · Carmen Díaz                   │
│                                                          │
│  Notas marginales                                        │
│  • 20-05-1975 Confirmado en esta parroquia (ver partida) │
│  • 11-01-1990 Contrajo matrimonio con …                  │
```

### 6.5 Impresión

- Vista `/certificados/<uuid>/imprimir/` con `@media print` (A4 / Carta), sin navbar.
- Al abrirla se crea `EmisionCertificado` (petición **POST** desde el botón Imprimir con CSRF; la vista
  de impresión es el resultado del POST → redirect a la vista GET con el folio).
- Encabezado: parroquia, diócesis, título "Certificado de Bautismo" (o el que corresponda).
- Pie: folio de emisión, fecha/hora, usuario emisor, espacio para firma y timbre.
- Marca de agua diagonal **"DOCUMENTO DE DEMOSTRACIÓN — SIN VALIDEZ"** mientras `es_demo=True`.
- `window.print()` desde un JS estático (no inline, por CSP).

---

## 7. Datos de muestra (`seed_demo`)

Comando `python manage.py seed_demo [--partidas N]` (por defecto 1.500):

- 1 diócesis, 3 parroquias (San Alberto de Sicilia + 2 ficticias) para probar el alcance.
- Usuarios demo: `parroco_sas`, `secretaria_sas`, `digitador_sas`, `secretaria_otra`, `admin`.
  Contraseñas desde variable de entorno `DEMO_PASSWORD`; nunca en código.
- Personas sintéticas: nombres y apellidos chilenos frecuentes, RUT con **dígito verificador válido**
  en el rango correspondiente a la época, ~40 % sin RUT (registros antiguos).
- Fechas entre 1940 y 2024; libros numerados coherentemente por década.
- Coherencia: 60 % de bautizados con confirmación, 35 % con matrimonio, con notas marginales cruzadas.
- Idempotente: `--reset` borra solo datos demo (marcados) y regenera.

Si se cuenta con partidas reales autorizadas para la presentación, se cargan con un comando aparte
(`importar_csv`) que **no** se versiona con datos, y solo en un entorno que cumpla §5.

---

## 8. Plan de ejecución por sprints

Cada sprint: rama `feature/sprint-N` desde `develop`, PR a `develop`, tag al cerrar, entrada en `bitacora.md`.

### Sprint 0 — Base técnica
1. `requirements.in` / `requirements.txt` con hashes.
2. Proyecto Django con settings `base/dev/prod`, `django-environ`, `.env.example`.
3. `AUTH_USER_MODEL` personalizado (aunque esté vacío).
4. Dockerfile multi-stage, usuario no-root; `docker-compose.yml` con `db`, `web`, `nginx`.
5. Settings de seguridad §5.1 ya en `prod.py`; `check --deploy` limpio con `prod`.
6. `/health/` (sin datos, sin auth).
7. `ruff`, `pytest`, `pip-audit`, `bandit` configurados; `README` con levantamiento.

**Hecho cuando:** `docker compose up --build` levanta y `/health/` responde 200; `pytest` pasa.

### Sprint 1 — Identidad y acceso
1. App `cuentas`: Usuario, grupos (migración de datos que crea los 4 grupos con sus permisos).
2. App `territorial`: Diocesis, Parroquia.
3. Login/logout con plantilla §6.1, `django-axes`, validadores, expiración.
4. Middleware "login requerido por defecto" con whitelist (`/login/`, `/health/`, estáticos).
5. App `auditoria`: modelo append-only + registro de LOGIN_OK / LOGIN_FALLIDO / LOGOUT (señales).
6. `base.html` con navbar vertical §6.2 (ítems aún sin destino).

**Hecho cuando:** CA-1, CA-2, CA-8 pasan; tests de que toda URL sin sesión redirige al login.

### Sprint 2 — Modelo sacramental y datos
1. App `sacramentos`: modelos §4.3, índices §4.5 (migración con extensiones).
2. `apps/core`: validador/normalizador de RUT, normalizador de nombres, `ParroquiaScopedQuerySet`.
3. Admin Django de solo lectura para partidas (el admin del sistema no consulta datos; este admin es para
   desarrollo y queda deshabilitado en `prod`).
4. `seed_demo` §7.

**Hecho cuando:** `seed_demo` genera datos coherentes; tests de RUT y de `visibles_para`.

### Sprint 3 — Home, búsqueda y ficha
1. Home con conteos por sacramento.
2. Vista de búsqueda por sacramento (una vista parametrizada por tipo, tres URLs).
3. Ficha con participantes y notas marginales (enlaces a partidas relacionadas, respetando alcance).
4. Auditoría BUSQUEDA / VER_FICHA / ACCESO_DENEGADO.
5. Límite de búsquedas por usuario (p. ej. 30/min, con caché de Django).

**Hecho cuando:** CA-3, CA-4, CA-5, CA-6 pasan.

### Sprint 4 — Impresión y cierre
1. App `certificados`: `EmisionCertificado`, folio correlativo por parroquia y año (con `select_for_update`).
2. Vista de impresión §6.5 con hoja de estilos de impresión.
3. Auditoría IMPRIMIR.
4. Páginas de error propias.
5. Suite de tests de permisos: para cada rol × cada URL, resultado esperado según §3.
6. Escaneo OWASP ZAP baseline contra el entorno local en modo `prod`; corregir hallazgos.

**Hecho cuando:** CA-7, CA-9, CA-10 pasan y todas las condiciones de aceptación están verdes.

---

## 9. Reglas para quien implementa

- No introducir dependencias fuera de §1 sin registrarlo en la bitácora con el motivo.
- No usar `raw()`, `extra()`, `|safe`, `mark_safe`, `csrf_exempt`, ni JS/CSS inline.
- Ninguna vista sin `LoginRequiredMixin` (o equivalente) y chequeo de permiso explícito.
- Toda consulta de partidas pasa por `visibles_para()`.
- No loguear datos personales en `logging`; usar ids.
- Cada sprint termina con: tests en verde, `ruff` limpio, `pip-audit` limpio, `check --deploy` limpio,
  entrada en `bitacora.md`.

---

## 10. Fases posteriores — notas técnicas anticipadas

| Fase | Nota técnica |
| --- | --- |
| 1 — Piloto | Activar `django-otp` obligatorio; versionado de partidas (tabla de historial); respaldos cifrados con `pg_dump` + `age`/`gpg` |
| 2 — IA | Servicio separado (puede ser Go o Python) que recibe imágenes, guarda con SHA-256, produce transcripción propuesta → cola `BORRADOR` → validación humana. El modelo de datos ya soporta `texto_transcrito` y estados |
| 3 — Firma | `EmisionCertificado` genera PDF; se envía a la API del prestador acreditado; se guarda PDF firmado y código de verificación; página pública `/verificar/<codigo>/` que muestra solo validez, no datos |
| 4 — Ciudadano | OIDC (ClaveÚnica usa OpenID Connect); match persona ↔ RUT autenticado; el ciudadano solo ve partidas cuyo `persona.rut` coincide; esto es un **frontend separado** con superficie mínima |
| Escala nacional | Particionado de `Partida` por diócesis; réplicas de lectura; evaluar búsqueda dedicada (OpenSearch) solo si `pg_trgm` deja de cumplir el p95 |
