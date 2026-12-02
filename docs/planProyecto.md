# ⛪ Parroquiapp — Plan de Proyecto

> **Registro sacramental histórico digitalizado**
> Bautizos, confirmaciones y matrimonios: de los libros parroquiales manuscritos a una base de datos
> única, consultable, auditada y —en fases futuras— certificable con firma electrónica avanzada.

---

## 📌 Ficha del Proyecto

| Campo | Valor |
| --- | --- |
| **Nombre** | Parroquiapp |
| **Versión** | 0.1 — Fase 0 (demostración) |
| **Autor** | Alfredo Moya |
| **Rubro** | Gestión documental eclesiástica / Registro histórico de personas |
| **Parroquia piloto** | Parroquia San Alberto de Sicilia |
| **Stack** | Django 5.2 LTS · Python 3.13 · PostgreSQL 17 · Nginx · Docker · Bootstrap 5.3 + HTMX |
| **Estado** | Planificación — Fase 0 |
| **Especificación técnica** | [`ESPECIFICACIONES_TECNICAS.md`](ESPECIFICACIONES_TECNICAS.md) |
| **Bitácora** | [`bitacora.md`](bitacora.md) |

---

## 🏷️ Naming — Nombre del Proyecto

**Nombre de trabajo:** `Parroquiapp`
*Combina `parroquia` con el sufijo `app`. Corto y directo. Queda abierto a revisión si el proyecto
escala a nivel diocesano (p. ej. un nombre que no ate el producto a una sola parroquia).*

---

## 1. Introducción

**Parroquiapp** es una plataforma web para **registrar, consultar e imprimir** las partidas
sacramentales (bautismo, confirmación y matrimonio) que hoy existen solo en **libros físicos
manuscritos** custodiados por cada parroquia.

El objetivo final es **unificar el proceso a nivel de Iglesia**: entregar el hardware para
digitalizar los libros, transcribirlos con IA (con revisión humana) y dejar la información en
una base de datos única, desde la cual el personal parroquial —y más adelante la propia persona,
vía ClaveÚnica— pueda obtener sus certificados.

La **Fase 0** es una demostración funcional para presentar el proyecto: login, buscador por
sacramento, ficha de la partida e impresión, operando sobre datos de muestra.

---

## 2. Contexto del Proceso (situación actual)

- Cada parroquia lleva **libros propios** por sacramento, organizados por **libro / folio / número de partida**.
- Los registros son **manuscritos**, con caligrafías y formatos que cambian según la época.
- Sobre la partida de bautismo se anotan **notas marginales** (confirmación, matrimonio, nulidades, etc.):
  el libro de bautismos funciona en la práctica como el registro maestro de la persona.
- Para pedir un certificado, la persona debe **saber en qué parroquia** se celebró el sacramento,
  acudir o llamar, y la secretaría **busca a mano** en los libros.
- El certificado lo **firma físicamente el párroco** y se timbra.
- Cada parroquia tiene **su propio procedimiento**; no existe un registro centralizado consultable.

### Flujo actual (simplificado)

```mermaid
flowchart LR
    P[Persona solicita certificado] --> S[Secretaría parroquial]
    S --> L[Búsqueda manual en libros]
    L --> R{¿Encontrada?}
    R -- No --> O[Derivar a otra parroquia]
    R -- Sí --> C[Redacción del certificado]
    C --> F[Firma física del párroco + timbre]
    F --> E[Entrega presencial]
```

---

## 3. Problemática

1. **Búsqueda lenta y dependiente de la memoria** de la persona y del personal.
2. **Riesgo de pérdida irreversible**: libros únicos expuestos a deterioro, humedad, incendio o extravío.
3. **Procesos heterogéneos** entre parroquias; no hay estándar de datos ni de certificado.
4. **Dependencia de la firma física** del párroco, lo que obliga a la presencialidad.
5. **Sin trazabilidad**: no queda registro de quién consultó o emitió qué documento.

---

## 4. Solución Propuesta

| Capa | Qué resuelve | Fase |
| --- | --- | --- |
| Registro digital estructurado | Partidas como datos (no solo imágenes), con referencia a libro/folio/partida | 0 |
| Buscador tolerante | Busca por nombre (con o sin tildes, aproximado), RUT, fecha, parroquia | 0 |
| Ficha + impresión | Certificado imprimible con folio de emisión y registro de auditoría | 0 |
| Perfiles y auditoría | Solo personal autorizado consulta y emite; toda acción queda registrada | 0 |
| Digitalización + IA | Escaneo de libros y transcripción asistida (HTR) con validación humana | 2 |
| Firma electrónica avanzada | Certificados válidos sin firma física, vía prestador acreditado (Ley 19.799) | 3 |
| Portal ciudadano | La persona obtiene sus certificados autenticándose con ClaveÚnica | 4 |

---

## 5. Roles y Pantallas

| Rol | Qué hace | Fase |
| --- | --- | --- |
| **Administrador del sistema** | Gestiona usuarios, parroquias y parámetros. No emite certificados. | 0 |
| **Párroco** | Consulta, valida partidas, emite e imprime certificados de su parroquia. | 0 |
| **Secretaría parroquial** | Consulta, registra partidas, emite e imprime certificados de su parroquia. | 0 |
| **Digitador** | Registra/transcribe partidas; no emite certificados. | 0 (pantalla en Fase 1) |
| **Auditor / Curia** | Solo lectura sobre la bitácora de auditoría y estadísticas. | 1 |
| **Ciudadano** | Consulta y descarga sus propios certificados (ClaveÚnica). | 4 |

**Pantallas Fase 0:**

1. **Login** — encabezado "Parroquia San Alberto de Sicilia".
2. **Home** — barra de navegación **vertical a la izquierda** (estilo panel Linux) con tres opciones:
   **Bautizos · Confirmación · Matrimonio**.
3. **Búsqueda** (una por sacramento) — campo único "¿Qué dato recuerda?" + filtros opcionales
   (nombre, apellidos, RUT, fecha aproximada, parroquia).
4. **Ficha de partida** — datos completos + libro/folio/partida + notas marginales.
5. **Vista de impresión** — certificado con formato estándar, folio de emisión y marca
   "DOCUMENTO DE DEMOSTRACIÓN — SIN VALIDEZ" mientras dure la Fase 0.

Los mockups de referencia están en [`ESPECIFICACIONES_TECNICAS.md` §6](ESPECIFICACIONES_TECNICAS.md#6-mockups-fase-0).

---

## 6. Alcance de la Fase 0 (demostración)

**Incluye:**
- Login con perfiles y cierre de sesión por inactividad.
- Home con navbar vertical y los tres módulos.
- Búsqueda, ficha e impresión por sacramento.
- Datos de muestra cargables con un comando (`seed_demo`).
- Bitácora de auditoría (login, búsqueda, visualización, impresión).
- Multi-parroquia en el modelo de datos desde el día uno (aunque se muestre una sola).

**No incluye:**
- Digitalización de libros ni IA.
- Firma electrónica, ClaveÚnica, portal ciudadano.
- Edición masiva o carga desde planillas.

> ⚠️ **Sobre los "datos de muestra reales"**: las partidas sacramentales revelan la **religión**
> de una persona, que es un **dato sensible** según la Ley 19.628 y la nueva Ley 21.719 de
> protección de datos personales (cuya entrada en vigencia es **diciembre de 2026**). Para la
> demostración se recomienda usar **datos sintéticos con formato real** (nombres, RUT válidos,
> fechas y libros verosímiles) o datos reales **anonimizados**. Solo cargar partidas reales con
> autorización expresa de la parroquia/diócesis y en un servidor que cumpla la Fase 1 de seguridad.

---

## 7. Modelo de Datos (resumen)

Detalle completo en [`ESPECIFICACIONES_TECNICAS.md` §4](ESPECIFICACIONES_TECNICAS.md#4-modelo-de-datos).

```mermaid
erDiagram
    DIOCESIS ||--o{ PARROQUIA : agrupa
    PARROQUIA ||--o{ LIBRO : custodia
    LIBRO ||--o{ PARTIDA : contiene
    PERSONA ||--o{ PARTIDA : "es sujeto de"
    PARTIDA ||--o{ PARTICIPANTE : "padres, padrinos, testigos"
    PARTIDA ||--o{ NOTA_MARGINAL : anota
    PARTIDA ||--o{ EMISION_CERTIFICADO : genera
    USUARIO ||--o{ EVENTO_AUDITORIA : produce
```

**Principios:**
- **La partida es la unidad**, no la persona: reproduce fielmente el libro (libro, folio, número).
- **Persona** es una entidad de enlace, para unir el bautismo, la confirmación y el matrimonio de
  la misma persona. El RUT es **opcional** (los registros antiguos no lo tienen).
- **Nada se borra ni se sobrescribe**: una corrección es una nueva versión o una nota marginal,
  igual que en el libro físico.

---

## 8. Arquitectura Técnica

| Capa | Tecnología |
| --- | --- |
| Frontend | Django Templates + Bootstrap 5.3 + HTMX (sin SPA) |
| Backend | Django 5.2 LTS (Python 3.13) |
| Base de datos | PostgreSQL 17 (+ `pg_trgm`, `unaccent`) |
| Servidor web | Nginx (reverse proxy, TLS, cabeceras) |
| App server | Gunicorn |
| Contenedores | Docker + Docker Compose |
| Control de versiones | Git / GitHub (`develop` → `main`) |

```mermaid
flowchart LR
    U[Navegador] -->|HTTPS| N[Nginx]
    N -->|proxy| G[Gunicorn / Django]
    G --> P[(PostgreSQL 17)]
    G --> A[(Bitácora de auditoría)]
    N --> S[/static/]
```

### 8.1 Decisión de stack: Django vs Go

**Decisión: Django para Fase 0 y Fase 1. Go solo si un componente concreto lo justifica, como
servicio aparte, sin migrar la aplicación.**

| Criterio | Django | Go |
| --- | --- | --- |
| Tiempo a demo funcional | **Días**: auth, admin, ORM, migraciones, formularios y plantillas vienen incluidos | Semanas: hay que elegir y ensamblar router, ORM/SQL, sesiones, CSRF, migraciones, plantillas |
| Seguridad por defecto | **CSRF, escape XSS, ORM parametrizado, hashing de contraseñas, clickjacking, validadores** de serie | Todo se arma a mano; cada pieza es una oportunidad de error |
| Experiencia del equipo | Ya probada en producción (Estibapp) | Curva nueva |
| Tokens / costo de desarrollo con IA | Menos código generado, convenciones conocidas | Más código boilerplate por funcionalidad |
| Rendimiento bruto | Suficiente | Superior |
| Dónde estará el cuello de botella | **En la base de datos** (índices, búsqueda) | Igual: en la base de datos |

**Por qué el volumen no justifica Go.** Aun pensando en la población chilena viva y fallecida,
hablamos de decenas de millones de partidas. Es un volumen **de lectura** (buscar y mostrar),
no de alta concurrencia transaccional: una partida se escribe una vez y se consulta pocas veces.
Ese perfil lo resuelve **PostgreSQL bien indexado** (trigramas, particionado por diócesis si hiciera
falta, réplicas de lectura), no el lenguaje del backend. Django sobre esa base atiende sin problema
a todo el personal parroquial del país.

**Cuándo sí entraría Go (u otro servicio aparte):**
- El **pipeline de digitalización e IA** (Fase 2): procesamiento por lotes de imágenes.
- Una **API pública de alto tráfico** para el portal ciudadano (Fase 4), si las métricas lo exigen.

En ambos casos como **servicio independiente** que habla con la misma base de datos o vía API,
no reescribiendo la aplicación. Migrar todo de Django a Go más adelante sería caro y no aporta.

---

## 9. Seguridad

Diseñada desde el inicio bajo **OWASP Top 10 (2025)** y como meta **OWASP ASVS nivel 2**.
Matriz completa de controles en [`ESPECIFICACIONES_TECNICAS.md` §5](ESPECIFICACIONES_TECNICAS.md#5-seguridad--matriz-owasp).

**Fase 0 (obligatorio aunque sea demo):**
- Perfiles por rol **y por parroquia**: un usuario solo ve partidas de su(s) parroquia(s).
- Contraseñas con **Argon2**, política de contraseña, bloqueo por intentos fallidos.
- **Bitácora de auditoría append-only**: quién buscó qué, qué ficha abrió, qué imprimió.
- HTTPS obligatorio, cookies `Secure`/`HttpOnly`/`SameSite`, HSTS, CSP.
- Cierre de sesión por inactividad (15 min).
- Secretos en `.env`, nunca en el repositorio. Contenedores sin root.
- Marca de agua "SIN VALIDEZ" en toda impresión de Fase 0.

**Fase 1 (antes de cargar un solo dato real):**
- **2FA obligatorio** (TOTP). *A diferencia de Estibapp, aquí sí aplica: hay accesos desde muchas
  parroquias y los datos son sensibles.*
- Cifrado de respaldos, backups automáticos probados.
- Registro de tratamiento de datos y responsable designado (Ley 21.719).

---

## 10. Resiliencia / Contingencia

- Respaldos diarios cifrados de PostgreSQL, con restauración probada mensualmente.
- **Los libros físicos siguen siendo la fuente oficial** hasta que la Iglesia decida lo contrario;
  la aplicación es un índice y reproducción fiel, no un reemplazo legal.
- Las imágenes escaneadas (Fase 2) se guardan con hash para demostrar que no fueron alteradas.

---

## 11. Rendimiento (objetivos)

| Métrica | Fase 0 | Fase 1+ |
| --- | --- | --- |
| Usuarios concurrentes | 5 | 50 |
| Búsqueda p95 | < 500 ms sobre 100 mil partidas | < 500 ms sobre 10 millones |
| Tasa de error | < 1 % | < 0,5 % |
| Disponibilidad | — | > 99,5 % |

---

## 12. Infraestructura y Despliegue

| Etapa | Dónde | Con qué datos |
| --- | --- | --- |
| Fase 0 — demo | Local (Docker Compose) o un PaaS gratuito/económico | **Solo sintéticos o anonimizados** |
| Fase 1 — piloto | VPS propio con Docker Compose + Nginx + TLS (mismo patrón probado en Estibapp) | Reales, con autorización |
| Fase 3+ | Proveedor con región/garantías acordadas con la diócesis | Reales |

> Un hosting gratuito es aceptable para mostrar la demo, **no** para datos sensibles reales:
> no hay garantías de respaldo, ubicación de los datos ni continuidad.

---

## 🗺️ Roadmap por Fases (Sprints)

> Cada sprint cierra con un objetivo **demostrable**. El detalle técnico de cada uno está en
> [`ESPECIFICACIONES_TECNICAS.md` §8](ESPECIFICACIONES_TECNICAS.md#8-plan-de-ejecución-por-sprints).

### ✅ Fase 0 — Demostración *(construida 02-12-2026; pendiente QA manual y ZAP — ver [`QA.md`](QA.md))*

#### ✅ Sprint 0 — Base técnica
- Scaffold Django + PostgreSQL + Nginx + Docker Compose, settings separados (base/dev/prod).
- Seguridad base configurada (cabeceras, cookies, Argon2, CSP) desde el primer commit.
- Health check.

#### ✅ Sprint 1 — Identidad y acceso
- Login "Parroquia San Alberto de Sicilia", logout, expiración por inactividad, bloqueo por intentos.
- Roles y alcance por parroquia. Bitácora de auditoría.

#### ✅ Sprint 2 — Modelo sacramental y datos de muestra
- Modelos: Diócesis, Parroquia, Libro, Persona, Partida (3 tipos), Participante, Nota marginal.
- Comando `seed_demo` con datos sintéticos verosímiles.

#### ✅ Sprint 3 — Home, búsqueda y ficha
- Navbar vertical, buscador por sacramento (nombre aproximado, RUT, fecha), ficha de partida.

#### ✅ Sprint 4 — Impresión y cierre de demo
- Vista de impresión, folio de emisión, registro de emisiones, marca de agua.
- Pruebas automatizadas de permisos y de las condiciones de aceptación.

### 🔵 Fase 1 — Piloto parroquial
- 2FA, registro/edición de partidas con validación del párroco, versionado.
- Despliegue en VPS con TLS, backups, monitoreo. Pruebas de carga.

### 🔵 Fase 2 — Digitalización e IA
- Estación de escaneo, almacenamiento de imágenes con hash.
- Transcripción manuscrita asistida por IA → cola de revisión humana → partida validada.

### 🔵 Fase 3 — Firma electrónica avanzada
- Integración por API con un **prestador de servicios de certificación acreditado** (Ley 19.799).
- Certificado PDF firmado + código de verificación público.

### 🔵 Fase 4 — Portal ciudadano
- Autenticación con **ClaveÚnica** (requiere validar elegibilidad: hoy está orientada a
  organismos del Estado; puede requerir convenio o un intermediario).
- La persona descarga solo sus propios certificados.

---

## ✅ Condiciones de Aceptación (Fase 0)

| # | Criterio (Dado → Cuando → Entonces) | Cómo se verifica |
| --- | --- | --- |
| CA-1 | **Dado** un usuario activo, **cuando** ingresa credenciales correctas, **entonces** llega al Home con la navbar vertical. | Login con cada rol. |
| CA-2 | **Dado** 5 intentos fallidos, **cuando** intenta de nuevo, **entonces** la cuenta queda bloqueada temporalmente y se registra el evento. | Prueba automatizada. |
| CA-3 | **Dado** un usuario de la parroquia A, **cuando** busca o abre por URL una partida de la parroquia B, **entonces** no la ve (404) y se registra el intento. | Prueba automatizada (IDOR). |
| CA-4 | **Dado** el módulo Bautizos, **cuando** se busca "jose perez" sin tildes, **entonces** aparece "José Pérez". | Búsqueda manual. |
| CA-5 | **Dado** un RUT con o sin puntos/guion, **cuando** se busca, **entonces** encuentra la misma partida; un RUT con dígito verificador inválido muestra error. | Prueba automatizada. |
| CA-6 | **Dado** una partida encontrada, **cuando** se abre la ficha, **entonces** muestra libro, folio, número, datos y notas marginales. | Revisión visual. |
| CA-7 | **Dado** una ficha, **cuando** se imprime, **entonces** se genera un folio de emisión único, queda registrado quién imprimió y el documento lleva la marca "SIN VALIDEZ". | Revisión + tabla de emisiones. |
| CA-8 | **Dado** 15 minutos sin actividad, **cuando** el usuario intenta navegar, **entonces** vuelve al login. | Prueba manual. |
| CA-9 | **Dado** el repositorio, **cuando** se ejecuta `docker compose up --build` y `seed_demo`, **entonces** la demo funciona en otro equipo. | Montaje reproducible. |
| CA-10 | **Dado** el sitio desplegado, **cuando** se analiza con un escáner de cabeceras, **entonces** obtiene HSTS, CSP, X-Frame-Options y cookies seguras. | securityheaders / ZAP baseline. |

---

## 13. Control de versiones

- `main`: solo versiones aprobadas. `develop`: trabajo diario. `feature/<nombre>`: cada sprint.
- Convención de commits: `feat:`, `fix:`, `config:`, `docs:`, `refactor:`, `security:`.
- Cada sprint cerrado genera un tag (`v0.1-sprint0`, …).

## 14. Registro de bugs críticos

*(sin registros)*

## 15. Registro de incidentes

*(sin registros)*

## 16. Checklist de producción

- [ ] `DEBUG=False`, `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` acotados.
- [ ] `python manage.py check --deploy` sin advertencias.
- [ ] TLS válido y redirección HTTP → HTTPS.
- [ ] Backups automáticos y una restauración probada.
- [ ] Superusuario con 2FA; ninguna cuenta compartida.
- [ ] Dependencias auditadas (`pip-audit`) y versiones fijadas.
- [ ] Datos reales solo con autorización escrita.

## 17. Riesgos y pendientes de definición

| Riesgo / pregunta | Impacto | Responsable |
| --- | --- | --- |
| Autorización de la diócesis/arzobispado para digitalizar y centralizar | Bloqueante para Fase 1 | Dirección del proyecto |
| Base de licitud del tratamiento de datos sensibles (Ley 21.719) | Bloqueante para datos reales | Asesoría legal |
| Validez canónica de un certificado con firma electrónica | Bloqueante para Fase 3 | Curia / canciller |
| Acceso a ClaveÚnica para una entidad no estatal | Bloqueante para Fase 4 | Dirección del proyecto |
| Calidad de la transcripción IA en manuscritos antiguos | Define costo de revisión humana | Equipo técnico (piloto Fase 2) |
