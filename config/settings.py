from datetime import timedelta
from pathlib import Path

import environ
from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DJANGO_DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env("DJANGO_DEBUG")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# HTTPS hardening. The first three are on by default when DEBUG is off, and each can
# be set from the environment. HSTS is an explicit choice: a browser that has seen it
# insists on HTTPS for that long, so start small.
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=not DEBUG)
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=not DEBUG)
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)
# Only when a reverse proxy terminates TLS and sets (and overwrites) this header,
# or a client could fake HTTPS.
if env.bool("BEHIND_TLS_PROXY", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Browser front ends served from another origin (the customer portal in
# frontend/). Empty by default: no CORS headers are sent, so browsers keep blocking
# cross-origin calls. Sign-in uses a Bearer header, not cookies, so credentials stay
# off. Idempotency-Key is a custom header and must be allowed explicitly.
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=[])
CORS_URLS_REGEX = r"^/api/"
CORS_ALLOW_HEADERS = (*default_headers, "idempotency-key")
CORS_EXPOSE_HEADERS = ["Idempotent-Replayed", "Retry-After"]

SHARED_APPS = [
    "django_tenants",  # must be first
    "corsheaders",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "accounts",
    "organizations",
]

# Apps whose tables live in every organization's schema (lockers and parcels
# will be added here).
TENANT_APPS = [
    "django.contrib.contenttypes",
    "lockers",
    "parcels",
    "idempotency",
]

INSTALLED_APPS = SHARED_APPS + [app for app in TENANT_APPS if app not in SHARED_APPS]

TENANT_MODEL = "organizations.Organization"
DATABASE_ROUTERS = ("django_tenants.routers.TenantSyncRouter",)

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"]["ENGINE"] = "django_tenants.postgresql_backend"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
}

AUTH_USER_MODEL = "accounts.User"
PHONE_DEFAULT_REGION = env("PHONE_DEFAULT_REGION", default="IR")

OTP_LENGTH = 6
OTP_TTL_SECONDS = 120
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_COOLDOWN_SECONDS = 60

SMS_BACKEND = env("SMS_BACKEND", default="accounts.sms.ConsoleSmsBackend")
SMS_API_URL = env("SMS_API_URL", default="")
SMS_API_KEY = env("SMS_API_KEY", default="")
SMS_SENDER = env("SMS_SENDER", default="")
SMS_TIMEOUT = env.float("SMS_TIMEOUT", default=5.0)
SMS_PHONE_FIELD = env("SMS_PHONE_FIELD", default="to")
SMS_MESSAGE_FIELD = env("SMS_MESSAGE_FIELD", default="message")
SMS_SENDER_FIELD = env("SMS_SENDER_FIELD", default="from")

OTP_HMAC_KEY = env("OTP_HMAC_KEY", default="")
OTP_MAX_REQUESTS_PER_WINDOW = env.int("OTP_MAX_REQUESTS_PER_WINDOW", default=5)
OTP_RATE_WINDOW_SECONDS = 3600
# Closed or expired challenges are deleted after this many days. It must be
# longer than the rate window (see accounts/maintenance.py).
OTP_CHALLENGE_RETENTION_DAYS = env.int("OTP_CHALLENGE_RETENTION_DAYS", default=30)

# Key that encrypts the client secrets of identity providers (ADR-0005). It is a
# Fernet key; generate one with:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
SSO_SECRET_KEY = env("SSO_SECRET_KEY", default="")
PARCEL_STORAGE_DAYS = env.int("PARCEL_STORAGE_DAYS", default=7)
DEVICE_BACKEND = env("DEVICE_BACKEND", default="devices.simulator.SimulatedDevice")
IDEMPOTENCY_TTL_HOURS = env.int("IDEMPOTENCY_TTL_HOURS", default=24)
# Must be far longer than any device timeout (see parcels/recovery.py).
PICKUP_RECOVERY_MINUTES = env.int("PICKUP_RECOVERY_MINUTES", default=5)

REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

# Celery gets its own Redis database, so flushing the cache never drops queued
# tasks. Results are not stored: the tasks report through the database.
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_IGNORE_RESULT = True
# How often the cleanup tasks run; what they delete is decided by their own rules.
PURGE_INTERVAL_SECONDS = env.float("PURGE_INTERVAL_SECONDS", default=86400.0)
CELERY_BEAT_SCHEDULE = {
    "expire-overdue-parcels": {
        "task": "parcels.expire_overdue",
        "schedule": env.float("PARCEL_EXPIRY_INTERVAL_SECONDS", default=300.0),
    },
    "recover-stuck-pickups": {
        "task": "parcels.recover_stuck_pickups",
        "schedule": env.float("PICKUP_RECOVERY_INTERVAL_SECONDS", default=60.0),
    },
    "purge-expired-idempotency-keys": {
        "task": "idempotency.purge_expired_keys",
        "schedule": PURGE_INTERVAL_SECONDS,
    },
    "purge-otp-challenges": {
        "task": "accounts.purge_otp_challenges",
        "schedule": PURGE_INTERVAL_SECONDS,
    },
    "flush-expired-tokens": {
        "task": "accounts.flush_expired_tokens",
        "schedule": PURGE_INTERVAL_SECONDS,
    },
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

# Number of reverse proxies in front of the app. 0 means X-Forwarded-For is
# ignored and the client IP is REMOTE_ADDR. Never leave this unset: DRF would then
# trust the whole forwarded header, and a forged one could dodge IP throttling.
REST_FRAMEWORK["NUM_PROXIES"] = env.int("TRUSTED_PROXY_COUNT", default=0)
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    "otp_request": env("OTP_REQUEST_IP_RATE", default="30/hour"),
    "otp_verify": env("OTP_VERIFY_IP_RATE", default="60/hour"),
    "token": env("TOKEN_IP_RATE", default="120/hour"),
    "pickup": env("PICKUP_IP_RATE", default="30/hour"),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=7)),
    # Every refresh issues a new refresh token and blacklists the old one, so a
    # stolen refresh token stops working as soon as the real client refreshes.
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}
