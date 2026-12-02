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
