"""Configuración común a todos los entornos."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()

SECRET_KEY = env("DJANGO_SECRET_KEY")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "apps.core",
    "apps.territorial",
    "apps.cuentas",
    "apps.auditoria",
    "apps.sacramentos",
    "apps.certificados",
    "apps.liturgia",
    "apps.clima",
]

AUTH_USER_MODEL = "cuentas.Usuario"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "csp.middleware.CSPMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SinCacheMiddleware",
    "apps.core.middleware.LoginRequeridoMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.entorno",
                "apps.core.context_processors.validacion",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", default="parroquiapp"),
        "USER": env("POSTGRES_USER", default="parroquiapp"),
        "PASSWORD": env("POSTGRES_PASSWORD", default=""),
        "HOST": env("POSTGRES_HOST", default="db"),
        "PORT": env("POSTGRES_PORT", default="5432"),
        "ATOMIC_REQUESTS": True,
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Autenticación -------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"

# Rutas accesibles sin sesión (el resto exige login; ver apps.core.middleware).
RUTAS_PUBLICAS = ["/login/", "/health/", "/static/"]

# --- Sesión (expiración por inactividad: 15 min) -----------------------------
SESSION_COOKIE_AGE = 15 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# --- django-axes: 5 intentos -> bloqueo de 15 min -----------------------------
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)
AXES_LOCKOUT_PARAMETERS = ["ip_address", "username"]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_CALLABLE = "apps.cuentas.views.respuesta_bloqueo"
AXES_IPWARE_META_PRECEDENCE_ORDER = ["HTTP_X_FORWARDED_FOR", "REMOTE_ADDR"]

# --- CSP (django-csp 4.x): sin 'unsafe-inline' --------------------------------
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

# Parroquia cuya información pública (clima y ubicación) se muestra en la pantalla de ingreso.
PARROQUIA_PUBLICA_CODIGO = env("PARROQUIA_PUBLICA_CODIGO", default="SAS")

# --- Límite de tasa de búsquedas por usuario (A06) ----------------------------
LIMITE_BUSQUEDAS_POR_MINUTO = env.int("LIMITE_BUSQUEDAS_POR_MINUTO", default=30)

# Mientras sea True, todo certificado se emite como DEMOSTRACIÓN (sin validez).
MODO_DEMO = env.bool("MODO_DEMO", default=True)
CERTIFICADOS_ES_DEMO = env.bool("CERTIFICADOS_ES_DEMO", default=MODO_DEMO)
# Con datos reales solo se certifican partidas que el párroco validó (en la demo se permite).
CERTIFICADOS_EXIGEN_VALIDACION = env.bool("CERTIFICADOS_EXIGEN_VALIDACION", default=not MODO_DEMO)

# --- Lectura del día (feed público de Evangelizo.org) --------------------------
LITURGIA_HABILITADA = env.bool("LITURGIA_HABILITADA", default=True)
LITURGIA_URL = "https://feed.evangelizo.org/v2/reader.php"
LITURGIA_TIMEOUT = 4  # segundos
LITURGIA_REINTENTO = 300  # segundos sin reintentar tras un fallo

# Las etiquetas de mensajes se usan como clase de Bootstrap (alert-danger).
MESSAGE_TAGS = {40: "danger"}

# --- Clima actual (Open-Meteo.com) -------------------------------------------------
CLIMA_HABILITADO = env.bool("CLIMA_HABILITADO", default=True)
CLIMA_URL = "https://api.open-meteo.com/v1/forecast"
CLIMA_GEOCODIFICACION_URL = "https://geocoding-api.open-meteo.com/v1/search"
CLIMA_TIMEOUT = 4  # segundos
CLIMA_TTL = 1800  # 30 minutos en caché
CLIMA_REINTENTO = 300  # segundos sin reintentar tras un fallo

# --- Internacionalización -----------------------------------------------------
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True
USE_THOUSAND_SEPARATOR = True

# --- Estáticos -----------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Ruta del admin de Django (no obvia; en producción se define por entorno).
ADMIN_URL = env("DJANGO_ADMIN_URL", default="gestion-dev/")
# El admin de partidas (solo lectura) es una herramienta de desarrollo.
ADMIN_SACRAMENTOS_HABILITADO = False

# Rol de BD de la aplicación al que se le revoca UPDATE/DELETE sobre la auditoría.
AUDITORIA_ROL_BD_APP = env("AUDITORIA_ROL_BD_APP", default="")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"consola": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["consola"], "level": "INFO"},
}
