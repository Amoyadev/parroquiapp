# Despliegue — Parroquiapp

Cómo dejar la aplicación en una URL. Todo el flujo usa Docker Compose en modo **producción**
(`config.settings.prod`: `DEBUG` apagado, cookies seguras, HSTS, CSP) y Cloudflare Tunnel para el TLS.

> **Regla:** mientras los datos sean los de demostración (sintéticos), cualquiera de estas opciones sirve.
> **Con datos reales de personas, ninguna de las opciones gratuitas es adecuada** (dato sensible,
> Ley 19.628 / 21.719): hace falta un servidor propio con respaldos cifrados. Ver `planProyecto.md` §9 y §12.

---

## 1. Opción recomendada para QA y demo: tu equipo + Cloudflare Tunnel (gratis)

Sin cuenta, sin tarjeta, sin abrir puertos. La app corre en tu equipo y Cloudflare le entrega una URL
pública con HTTPS.

```bash
scripts/publicar_demo.sh            # solo local: http://127.0.0.1:8081 (no expone nada)
scripts/publicar_demo.sh rapido     # además imprime una URL https://xxxx.trycloudflare.com
scripts/publicar_demo.sh detener    # baja el túnel público (la app local sigue arriba)
```

La primera vez, el script:
1. Genera `.env.prod` con secretos aleatorios (clave de Django, clave de la base, ruta del admin,
   y `DEMO_PASSWORD`, la contraseña de **todos** los usuarios demo). Ese archivo no se versiona.
2. Construye las imágenes, levanta `db`, `web` (migraciones automáticas) y `nginx`.
3. Carga los datos de demostración y, si existe `data/muestras/bautizos_1929_1930.tsv`, el Libro 1.

Para ingresar: usuario `secretaria_sas` (o `parroco_sas`, `digitador_sas`) y la clave que está en
`DEMO_PASSWORD` dentro de `.env.prod`.

**Limitaciones del modo rápido** (según la [documentación de Cloudflare](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)):
- La URL es aleatoria y **cambia cada vez** que se levanta el túnel.
- Está pensado para pruebas, no para producción; sin garantía de disponibilidad.
- La app solo responde mientras tu equipo esté encendido y Docker corriendo.
- **Cualquiera que tenga la URL puede ver la pantalla de login.** La protección es el login, el bloqueo
  por intentos y que los datos son sintéticos. Detén el túnel (`detener`) cuando no lo uses.

### Cómo viaja una petición

```
Navegador ──HTTPS──▶ Cloudflare ──túnel──▶ cloudflared ──▶ nginx ──▶ Django (gunicorn) ──▶ PostgreSQL
                      (TLS, IP real)       (red interna)    (solo red Docker, sin puertos al exterior)
```

nginx confía en `X-Forwarded-Proto` y `CF-Connecting-IP` (ver `nginx/cloudflare.conf`) **solo porque**
no es alcanzable desde fuera: el puerto publicado está atado a `127.0.0.1`. No publicar el puerto 80
de nginx hacia internet con esta configuración.

---

## 2. URL fija: túnel nombrado con `parroquiasanalberto.info`

Dominio del proyecto: **`parroquiasanalberto.info`**. La app se publica en
**`https://registro.parroquiasanalberto.info`** (el dominio raíz queda libre para un sitio público).

1. **Pasar el dominio a Cloudflare** (plan gratuito): *Add a site* → `parroquiasanalberto.info` → Cloudflare
   entrega dos servidores de nombres → en el registrador, reemplazar los *nameservers* por esos dos.
   Esperar a que Cloudflare marque el sitio como *Active* (de minutos a horas).
2. **Crear el túnel**: Zero Trust → *Networks → Tunnels → Create a tunnel* (Cloudflared) → nombre
   `parroquiapp` → copiar el **token** (la cadena larga que sigue a `--token` en el comando de Docker).
   Cloudflare puede pedir un método de pago al activar Zero Trust aunque el plan sea gratuito.
3. **Public hostname** del túnel: subdominio `registro`, dominio `parroquiasanalberto.info`,
   servicio **HTTP** → `nginx:80`.
4. **Pegar el token** en `.env.prod`, en la línea `TUNNEL_TOKEN=` (solo el token; no compartirlo ni
   subirlo a git). `DJANGO_ALLOWED_HOSTS` y `DJANGO_CSRF_TRUSTED_ORIGINS` ya apuntan a
   `registro.parroquiasanalberto.info`.
5. `scripts/publicar_demo.sh fijo`.

Verificar: `https://registro.parroquiasanalberto.info/login/` carga con candado y la respuesta trae
`Strict-Transport-Security`.

Esto, instalado en un VPS, es el camino para el **piloto (Fase 1)**: mismo `docker-compose.prod.yml`,
sin cambios.

---

## 3. Hosting gratuito permanente: qué hay y qué cuesta en la práctica

Revisado el 02-12-2026; estos planes cambian seguido, confirmar en cada sitio antes de decidir.

| Opción | ¿Sirve para esta app? | El problema |
| --- | --- | --- |
| **Tu equipo + túnel** (sección 1) | **Sí, para QA y demo** | Solo mientras el equipo esté encendido; URL cambiante en modo rápido |
| **Oracle Cloud Always Free** (VM propia) | Sí, es la única gratuita siempre encendida | Pide tarjeta y verificación; la cuota ARM se habría reducido (hay fuentes que dicen 2 OCPU / 12 GB); las VM inactivas pueden ser reclamadas; el servidor lo administras tú |
| **Render** (web gratis) | Solo para mostrar | Se duerme tras 15 min sin uso; su Postgres gratis **expira a los 30 días** |
| **Koyeb** | No | Hoy exige tarjeta; base de datos gratis muy limitada |
| **Fly.io** | No | Ya no tiene plan gratuito (solo prueba) |
| **Vercel** | No | Pensado para JavaScript sin estado; esta app necesita Docker y PostgreSQL permanente |

Fuentes: [State of Free Hosting 2026](https://snapdeploy.dev/state-of-free-hosting),
[Free backend hosting 2026](https://gregale.dev/articles/free-backend-hosting-tiers-compared),
[Free Docker hosting 2026](https://flywp.com/blog/9769/best-free-docker-hosting-platforms/).

**Recomendación:** QA y presentación con la sección 1. Cuando haga falta estar siempre arriba, un VPS
pequeño (2 GB de RAM) con la sección 2 cuesta del orden de unos pocos dólares al mes y es más simple y
predecible que combinar servicios gratuitos con restricciones distintas.

---

## 4. Operación

| Tarea | Comando |
| --- | --- |
| Ver registros | `docker compose -p parroquiapp_pub -f docker-compose.prod.yml --env-file .env.prod logs -f web` |
| Actualizar a una versión nueva | `git pull && scripts/publicar_demo.sh` (reconstruye; aplica migraciones) |
| Regenerar los datos demo | `… exec web python manage.py seed_demo --reset` |
| Respaldar la base | `… exec -T db pg_dump -U parroquiapp parroquiapp > respaldo.sql` (el `.sql` está en `.gitignore`) |
| Verificar la configuración | `scripts/check_deploy.sh` |

`…` = `docker compose -p parroquiapp_pub -f docker-compose.prod.yml --env-file .env.prod`.

### Notas de operación (añadidas 02-12-2026)
- **Salida a internet:** el servidor consulta `feed.evangelizo.org` (HTTPS) una vez al día para la lectura del día;
  no envía ningún dato del sistema. Si el firewall bloquea la salida, el inicio funciona sin la lectura.
- **Clima del inicio:** el servidor consulta `api.open-meteo.com` (HTTPS, una vez cada 30 minutos por parroquia) con las
  **coordenadas de la parroquia**; no envía ningún dato de personas. La ubicación se fija por parroquia con
  `… exec web python manage.py configurar_clima --parroquia SAS --comuna Recoleta --region "Región Metropolitana"`
  (usa el geocodificador de Open-Meteo). `CLIMA_HABILITADO=False` apaga la consulta.
- **Punto de ingreso:** cada ingreso guarda país, ciudad, región (si llegan), dispositivo e IP en la auditoría. Cloudflare siempre envía el país
  (`CF-IPCountry`); para la **ciudad** hay que activar en Cloudflare → Rules → Transform Rules → Managed Transforms →
  «Add visitor location headers». Esas cabeceras solo son de fiar mientras nginx no sea alcanzable sin pasar por Cloudflare.
- **Pantalla de ingreso:** muestra el clima y la liturgia del día de la parroquia `PARROQUIA_PUBLICA_CODIGO` (por defecto `SAS`).
- **Variables:** `MODO_DEMO` (por defecto `True`) marca lo ingresado como demostración y rotula los certificados;
  poner `False` solo al pasar a datos reales. `LITURGIA_HABILITADA=False` apaga la consulta externa.
- **Archivos estáticos con huella:** tras actualizar, los navegadores y Cloudflare piden el archivo nuevo solos.
- **Mantenimiento:** `… exec web python manage.py limpiar_cargas` descarta las cargas de Excel que nadie confirmó
  (más de 24 h) y borra las filas guardadas. Puede ir en un cron diario.

### Checklist antes de compartir la URL
- [ ] `.env.prod` existe y **no** está en git (`git check-ignore .env.prod`).
- [ ] Los usuarios demo usan `DEMO_PASSWORD` aleatoria (no la de desarrollo).
- [ ] La respuesta de `/login/` trae `Strict-Transport-Security` y cookies `Secure`.
- [ ] `/no-existe/` (con sesión) muestra la página 404 propia, sin trazas.
- [ ] Los datos son sintéticos o la parroquia autorizó por escrito su uso.
