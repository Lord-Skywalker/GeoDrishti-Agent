"""Same-origin deployment. No Google credentials, local databases or user uploads in static files."""

from .settings import *
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

DEBUG = False
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
if len(SECRET_KEY) < 48 or SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("Generate a strong production secret")
ALLOWED_HOSTS = [os.environ.get("RAILWAY_PUBLIC_DOMAIN") or os.environ.get("RENDER_EXTERNAL_HOSTNAME", "localhost")]
ROOT_URLCONF = "bhoomi_api.public_urls"
CORS_ALLOWED_ORIGINS = []
DATABASES = {
    "default": dj_database_url.parse(os.environ["DATABASE_URL"], ssl_require=True)
}
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("A persistent PostgreSQL database is required")
DATABASES["default"]["OPTIONS"]["sslmode"] = "verify-full"
DATABASES["default"]["OPTIONS"]["sslrootcert"] = str(BASE_DIR / "supabase-ca.crt")
DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_AGE = 3600
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_SAMESITE = "Strict"
SECURE_REFERRER_POLICY = "same-origin"
WHITENOISE_ROOT = BASE_DIR.parent / "frontend" / "dist"
WHITENOISE_INDEX_FILE = True
WHITENOISE_AUTOREFRESH = False
STATIC_URL = "/static/"
INSTALLED_APPS += ["axes"]
MIDDLEWARE += ["axes.middleware.AxesMiddleware"]
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 0.25
AXES_LOCKOUT_PARAMETERS = ["username"]
DATA_UPLOAD_MAX_NUMBER_FILES = 1
REST_FRAMEWORK = {"DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]}
