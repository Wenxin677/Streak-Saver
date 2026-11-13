"""Django settings for Streak Saver, configured from environment variables."""

import os
import secrets
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent

# Load KEY=value lines from .env if it exists. Real environment variables win.
if (env_file := BASE_DIR / ".env").exists():
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


# Playwright's sync API runs an event loop inside the thread that uses it, so
# Django would refuse every database and cache call there with
# SynchronousOnlyOperation: a failed check could not save its error or release
# its lock. The app is served by WSGI (gunicorn) and has no async views, so the
# guard has nothing to protect; the browser work runs in its own threads.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")


def env_bool(name, default):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name):
    return [
        item.strip() for item in os.environ.get(name, "").split(",") if item.strip()
    ]


DEBUG = env_bool("DEBUG", False)

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "SECRET_KEY environment variable is required when DEBUG is off."
        )
    # Ephemeral dev key: sessions reset on restart. Set SECRET_KEY in .env to keep them.
    SECRET_KEY = secrets.token_urlsafe(50)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
if render_host := os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(render_host)
    CSRF_TRUSTED_ORIGINS = [f"https://{render_host}"]
else:
    CSRF_TRUSTED_ORIGINS = []
CSRF_TRUSTED_ORIGINS += env_list("CSRF_TRUSTED_ORIGINS")
if DEBUG:
    ALLOWED_HOSTS += ["localhost", "127.0.0.1"]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "inbox",
    "streaks",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # Compresses HTML (a Streaks page is 245 KB raw, about 10 KB gzipped). The
    # only secret in a page is the CSRF token, which Django masks with a fresh
    # random pad on every response, so the size leak behind BREACH has nothing
    # stable to recover.
    "django.middleware.gzip.GZipMiddleware",
    "config.middleware.request_size_limit",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "config.middleware.private_pages",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
]

# The Settings page talks to the laptop helper (laptop/helper.py) on this port.
LAPTOP_HELPER_PORT = int(os.environ.get("LAPTOP_HELPER_PORT", "18765"))

SECURE_CSP = {
    "default-src": [CSP.SELF],
    "connect-src": [CSP.SELF, f"http://127.0.0.1:{LAPTOP_HELPER_PORT}"],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF],
    # Profile pictures come from TikTok's image hosts (inbox.services.AVATAR_HOSTS).
    "img-src": [
        CSP.SELF,
        "data:",
        "https://*.tiktokcdn.com",
        "https://*.tiktokcdn-us.com",
        "https://*.tiktokcdn-eu.com",
    ],
    "frame-ancestors": [CSP.NONE],
}

ROOT_URLCONF = "config.urls"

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
                "accounts.context_processors.nav_section",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60,
        conn_health_checks=True,
        # Neon's pooled address (host ends in -pooler) is PgBouncer in
        # transaction mode, which can't keep server-side cursors. Migrations
        # use DATABASE_URL_UNPOOLED instead (the Dockerfile's start command).
        disable_server_side_cursors=True,
    )
}

if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
    # Send now writes from a background thread while the request writes the
    # session. Without this, SQLite fails at once ("database is locked") when a
    # read-then-write transaction collides; IMMEDIATE waits for the lock instead.
    DATABASES["default"].setdefault("OPTIONS", {}).update(
        {"transaction_mode": "IMMEDIATE", "timeout": 20}
    )

AUTH_USER_MODEL = "accounts.User"
# Locks a username after 10 failed log-ins in 15 minutes (accounts/throttle.py).
AUTHENTICATION_BACKENDS = ["accounts.throttle.ThrottledModelBackend"]

# One cache shared by every process: log-in failure counts and the runner's
# one-at-a-time lock live in this table. build.sh runs createcachetable.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cache_entries",
        "OPTIONS": {"MAX_ENTRIES": 10_000},
    }
}

_PV = "django.contrib.auth.password_validation."
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": _PV + "UserAttributeSimilarityValidator"},
    {"NAME": _PV + "MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": _PV + "CommonPasswordValidator"},
    {"NAME": _PV + "NumericPasswordValidator"},
]

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets"]
# In production, file names carry a content hash and are cached for a year, so a
# revisit asks the server for no static file. Local runs and CI (DEBUG on) skip
# the hashing: the test runner turns DEBUG off itself and would find no manifest.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# Telegram bot for alerts (chat failing, streak lost). Both must be set; either
# empty turns alerts off.
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# Sign-up is open only for the first account (the owner) unless this is true.
SIGNUP_OPEN = env_bool("SIGNUP_OPEN", False)

# The streak picker posts up to four fields for each of up to 1000 chats. Django's
# default (1000) would refuse the save; request_size_limit still caps the body.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 5000

SESSION_COOKIE_AGE = 24 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

if not DEBUG:
    # Render terminates TLS and forwards plain HTTP with this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

SILENCED_SYSTEM_CHECKS = ["security.W021"]
