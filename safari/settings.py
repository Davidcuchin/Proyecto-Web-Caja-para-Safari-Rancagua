"""Django POS, desarrollo local y despliegue mediante variables de entorno."""
import os
import secrets
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
EN_VERCEL = os.environ.get("VERCEL") == "1"
ENTORNO_VERCEL = os.environ.get("VERCEL_ENV")
LOCAL = not EN_VERCEL and os.environ.get("SAFARI_PRODUCTION") != "1"
if LOCAL and (BASE_DIR / ".env").is_file():
    for entry in (BASE_DIR / ".env").read_text().splitlines():
        if entry.strip() and not entry.lstrip().startswith("#") and "=" in entry:
            name, value = entry.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip())

DEBUG = LOCAL and os.environ.get("DJANGO_DEBUG", "1") == "1"
TERMINAL_DEMO = os.environ.get("SAFARI_TERMINAL_DEMO") == "1" and (
    not EN_VERCEL or ENTORNO_VERCEL in {"preview", "production"}
)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not LOCAL:
        raise ImproperlyConfigured("Configura DJANGO_SECRET_KEY.")
    SECRET_KEY = secrets.token_urlsafe(50)

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"] if LOCAL else []
for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(","):
    if host := host.strip():
        ALLOWED_HOSTS.append(host)
for variable in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL"):
    if host := os.environ.get(variable):
        ALLOWED_HOSTS.append(host)
CSRF_TRUSTED_ORIGINS = [item for item in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if item]

ROOT_URLCONF = "safari.urls"
WSGI_APPLICATION = "safari.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.staticfiles", "negocio", "web",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "web.session.SesionOperativa",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request"]}}]
AUTH_USER_MODEL = "negocio.Usuario"
LOGIN_URL = "acceso"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 15}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
MFA_LOCAL = os.environ.get("SAFARI_MFA_LOCAL") == "1"
MFA_ENCRYPTION_KEY = os.environ.get("SAFARI_MFA_KEY", "")
if TERMINAL_DEMO:
    clave_demo = os.environ.get("SAFARI_DEMO_MFA_KEY")
    if clave_demo:
        MFA_ENCRYPTION_KEY = clave_demo
    elif EN_VERCEL and ENTORNO_VERCEL == "production":
        raise ImproperlyConfigured("Configura SAFARI_DEMO_MFA_KEY con la clave Fernet de la demo.")
MFA_EXEMPT_ACCOUNT = os.environ.get("SAFARI_MFA_EXEMPT_ACCOUNT", "").strip().lower()
SESSION_COOKIE_AGE = 8 * 60 * 60
if TERMINAL_DEMO:
    SESSION_COOKIE_NAME = "safari_demo_session"
    CSRF_COOKIE_NAME = "safari_demo_csrftoken"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not LOCAL
SECURE_SSL_REDIRECT = not LOCAL
SECURE_HSTS_SECONDS = 31536000 if not LOCAL else 0
if not LOCAL:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {"host_errors": {"class": "logging.StreamHandler"}},
        "loggers": {
            "django.security.DisallowedHost": {
                "handlers": ["host_errors"],
                "level": "ERROR",
                "propagate": False,
            },
        },
    }
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024
SAFARI_PUSH_PRIVATE_KEY = os.environ.get("SAFARI_PUSH_PRIVATE_KEY", "").strip()
SAFARI_PUSH_CONTACT = os.environ.get("SAFARI_PUSH_CONTACT", "").strip()


def _destino_postgres(url):
    servidor, punto, dominio = (url.hostname or "").partition(".")
    return (servidor.removesuffix("-pooler") + punto + dominio,
            url.port or 5432, unquote(url.path.lstrip("/")))


def database():
    if TERMINAL_DEMO and LOCAL:
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db-demo-tarjetas.sqlite3"}
    if LOCAL and os.environ.get("SAFARI_SQLITE") == "1":
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ.get(
            "SAFARI_SQLITE_PATH", BASE_DIR / "db-verificacion.sqlite3")}
    variable = "SAFARI_DEMO_DATABASE_URL" if TERMINAL_DEMO else "DATABASE_URL"
    url = os.environ.get(variable)
    if url:
        value = urlsplit(url)
        if value.scheme not in {"postgres", "postgresql"} or not value.hostname or not value.path.lstrip("/"):
            raise ImproperlyConfigured(f"{variable} debe apuntar a PostgreSQL.")
        if TERMINAL_DEMO and _destino_postgres(value) == _destino_postgres(urlsplit(os.environ.get("DATABASE_URL", ""))):
            raise ImproperlyConfigured("La terminal de demostración requiere una base de datos separada.")
        options = dict(parse_qsl(value.query))
        if not LOCAL:
            options["sslmode"] = options.get("sslmode") if options.get("sslmode") in {"verify-full", "verify-ca"} else "require"
        return {"ENGINE": "django.db.backends.postgresql", "NAME": unquote(value.path[1:]),
                "USER": unquote(value.username or ""), "PASSWORD": unquote(value.password or ""),
                "HOST": value.hostname, "PORT": value.port or 5432, "OPTIONS": options,
                "DISABLE_SERVER_SIDE_CURSORS": "-pooler" in value.hostname, "CONN_MAX_AGE": 0}
    if not LOCAL:
        raise ImproperlyConfigured(f"Configura {variable}.")
    return {"ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("POSTGRES_DB", "safari_local"),
            "USER": os.environ.get("POSTGRES_USER", "safari_local"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": "127.0.0.1", "PORT": os.environ.get("POSTGRES_PORT", "5433")}

DATABASES = {"default": database()}
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
