"""Django settings for Forkable-Test-Anvil.

Every value that changes between machines is read from environment variables
(or the ``.env`` file). See ``docs/configuration.md`` for the full list.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TypedDict

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

from anvil.core.dburl import parse_database_url
from anvil.core.env import env_bool, env_int, env_list, env_str, load_env_file


class AnvilSettings(TypedDict):
    """Shape of the ``ANVIL`` settings dict, so ``settings.ANVIL["X"]`` is typed
    precisely everywhere instead of widening to ``object`` (mypy infers the
    widest common type of an unannotated dict literal's values)."""

    VAULT_KEY: str
    BROWSER_CHANNEL: str
    HEADLESS: bool
    ACTION_TIMEOUT_MS: int
    ASSERT_TIMEOUT_MS: int
    NAVIGATION_TIMEOUT_MS: int
    TRACE_ON_FAILURE: bool
    TRACE_WITH_SECRETS: bool
    VIDEO_ON_FAILURE: bool
    WORKER_POLL_SECONDS: int
    WORKER_STALE_MINUTES: int
    AI_TIMEOUT_SECONDS: int
    HTTP_TIMEOUT_SECONDS: int
    MAX_CASES_PER_PLAN: int
    LOGIN_MAX_FAILURES: int
    LOGIN_LOCKOUT_MINUTES: int
    REMEMBER_ME_DAYS: int


BASE_DIR = Path(__file__).resolve().parent.parent
load_env_file(BASE_DIR / ".env")

# --------------------------------------------------------------------------- core
DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env_str("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is not set. Run `python scripts/bootstrap.py` to create a .env file.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["127.0.0.1", "localhost"])
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", [])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "anvil.core",
    "anvil.planning",
    "anvil.execution",
    "anvil.knowledge",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "anvil.core.middleware.WorkspaceMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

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
                "anvil.core.context_processors.anvil",
            ],
        },
    }
]

# ----------------------------------------------------------------------- database
DATA_DIR = Path(env_str("ANVIL_DATA_DIR", str(BASE_DIR / "var")))
if not DATA_DIR.is_absolute():
    DATA_DIR = BASE_DIR / DATA_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASES = {"default": parse_database_url(env_str("DATABASE_URL", "sqlite:///var/anvil.sqlite3"), BASE_DIR)}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------- auth & sessions
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = env_int("ANVIL_SESSION_HOURS", 12) * 3600

# ------------------------------------------------------------------- production
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
# Content Security Policy: scripts only from this server (no inline or third-party
# scripts), no plugins, no framing, and forms only post back here. Styles allow inline
# because htmx and Chart.js set styles at run time. ANVIL_CSP=false switches it off.
if env_bool("ANVIL_CSP", True):
    SECURE_CSP = {
        "default-src": [CSP.SELF],
        "script-src": [CSP.SELF],
        "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
        "img-src": [CSP.SELF, "data:"],
        "font-src": [CSP.SELF],
        "connect-src": [CSP.SELF],
        "object-src": [CSP.NONE],
        "base-uri": [CSP.SELF],
        "form-action": [CSP.SELF],
        "frame-ancestors": [CSP.NONE],
    }
if not DEBUG:
    SESSION_COOKIE_SECURE = env_bool("ANVIL_SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("ANVIL_SECURE_COOKIES", True)
    SECURE_SSL_REDIRECT = env_bool("ANVIL_SSL_REDIRECT", False)
    SECURE_HSTS_SECONDS = env_int("ANVIL_HSTS_SECONDS", 0)

# ------------------------------------------------------------- i18n & time zone
LANGUAGE_CODE = "en-us"
TIME_ZONE = env_str("ANVIL_TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True

# ----------------------------------------------------------- static & uploads
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = DATA_DIR / "staticfiles"
MEDIA_ROOT = DATA_DIR / "media"
MEDIA_URL = "media/"
DATA_UPLOAD_MAX_MEMORY_SIZE = env_int("ANVIL_MAX_UPLOAD_MB", 15) * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = DATA_UPLOAD_MAX_MEMORY_SIZE

# ------------------------------------------------------------ anvil specifics
ANVIL: AnvilSettings = {
    # Fernet key used to encrypt API keys, tokens and secret test data at rest.
    "VAULT_KEY": env_str("ANVIL_VAULT_KEY"),
    # Browser: "" = Playwright's bundled Chromium, "chrome" = installed Google Chrome,
    # "msedge" = installed Microsoft Edge.
    "BROWSER_CHANNEL": env_str("ANVIL_BROWSER_CHANNEL", ""),
    "HEADLESS": env_bool("ANVIL_HEADLESS", True),
    "ACTION_TIMEOUT_MS": env_int("ANVIL_ACTION_TIMEOUT_MS", 10_000),
    "ASSERT_TIMEOUT_MS": env_int("ANVIL_ASSERT_TIMEOUT_MS", 5_000),
    "NAVIGATION_TIMEOUT_MS": env_int("ANVIL_NAVIGATION_TIMEOUT_MS", 30_000),
    "TRACE_ON_FAILURE": env_bool("ANVIL_TRACE_ON_FAILURE", True),
    "TRACE_WITH_SECRETS": env_bool("ANVIL_TRACE_WITH_SECRETS", False),
    "VIDEO_ON_FAILURE": env_bool("ANVIL_VIDEO_ON_FAILURE", False),
    "WORKER_POLL_SECONDS": env_int("ANVIL_WORKER_POLL_SECONDS", 2),
    "WORKER_STALE_MINUTES": env_int("ANVIL_WORKER_STALE_MINUTES", 30),
    "AI_TIMEOUT_SECONDS": env_int("ANVIL_AI_TIMEOUT_SECONDS", 120),
    "HTTP_TIMEOUT_SECONDS": env_int("ANVIL_HTTP_TIMEOUT_SECONDS", 30),
    "MAX_CASES_PER_PLAN": env_int("ANVIL_MAX_CASES_PER_PLAN", 60),
    # Sign-in protection: after this many failed attempts for one username from one
    # address (or ten times as many from one address), sign-in waits LOCKOUT minutes.
    # 0 turns the limit off. Counts live in Django's cache, so with several server
    # processes configure a shared cache (see docs/deployment.md).
    "LOGIN_MAX_FAILURES": env_int("ANVIL_LOGIN_MAX_FAILURES", 5),
    "LOGIN_LOCKOUT_MINUTES": env_int("ANVIL_LOGIN_LOCKOUT_MINUTES", 15),
    # "Keep me signed in" keeps the session this long; otherwise it ends with the browser.
    "REMEMBER_ME_DAYS": env_int("ANVIL_REMEMBER_ME_DAYS", 14),
}

if not ANVIL["VAULT_KEY"] and not os.environ.get("ANVIL_ALLOW_MISSING_VAULT_KEY"):
    raise ImproperlyConfigured("ANVIL_VAULT_KEY is not set. Run `python scripts/bootstrap.py` to create a .env file.")

# --------------------------------------------------------------------- logging
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"mask_secrets": {"()": "anvil.core.logging.MaskSecretsFilter"}},
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)-7s %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "plain",
            "filters": ["mask_secrets"],
        },
    },
    "root": {"handlers": ["console"], "level": env_str("ANVIL_LOG_LEVEL", "INFO")},
    "loggers": {
        "django.server": {"level": "WARNING"},
    },
}
