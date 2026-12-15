"""Production configuration for RouteGuard's single HTTPS origin."""

import os
import dj_database_url
from .settings import *  # noqa: F403

DEBUG = False
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
ALLOWED_HOSTS = [
    host
    for host in (
        os.getenv("VERCEL_PROJECT_PRODUCTION_URL"),
        os.getenv("VERCEL_URL"),
        os.getenv("VERCEL_BRANCH_URL"),
        *os.getenv("DJANGO_ALLOWED_HOSTS", "").split(","),
    )
    if host
]
CSRF_TRUSTED_ORIGINS = ["https://" + host for host in ALLOWED_HOSTS]
CORS_ALLOWED_ORIGINS = []
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 3600
SECURE_REFERRER_POLICY = "same-origin"
DATABASES = {
    "default": dj_database_url.parse(
        os.environ["DATABASE_URL"], ssl_require=True, conn_max_age=0
    )
}
DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
CACHES["plans"] = {
    "BACKEND": "django.core.cache.backends.db.DatabaseCache",
    "LOCATION": "routeguard_plans",
    "TIMEOUT": 86400,
    "OPTIONS": {"MAX_ENTRIES": 350},
}
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
WHITENOISE_USE_FINDERS = True
