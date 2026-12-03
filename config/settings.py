import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY.")
    from django.core.management.utils import get_random_secret_key

    SECRET_KEY = get_random_secret_key()

ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework",
    "apps.accounts", "apps.agencies", "apps.crm", "apps.notifications", "apps.platform_core", "apps.finance", "apps.documents", "apps.flowengine", "apps.integrations", "apps.journey", "apps.portal", "apps.campaigns", "apps.procurement", "apps.inbox",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.agencies.middleware.WorkspaceMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "apps.notifications.context.navigation",
    ]},
}]
if os.getenv("DB_ENGINE") == "sqlite" and DEBUG:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3", "NAME": os.getenv("SQLITE_PATH", BASE_DIR / "db.sqlite3"),
    }}
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "agencyflow"),
        "USER": os.getenv("POSTGRES_USER", "agencyflow"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.getenv("POSTGRES_PORT", "5432"),
    }}
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{validator}"}
    for validator in (
        "UserAttributeSimilarityValidator", "MinimumLengthValidator",
        "CommonPasswordValidator", "NumericPasswordValidator",
    )
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
USE_TZ = True
TIME_ZONE = "Asia/Kolkata"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.platform_core.authentication.WorkspaceSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

OIDC_DISCOVERY_URL = os.getenv("OIDC_DISCOVERY_URL", "")
OIDC_ISSUER = os.getenv("OIDC_ISSUER", "")
OIDC_CLIENT_ID = os.getenv("OIDC_CLIENT_ID", "")
OIDC_CLIENT_SECRET = os.getenv("OIDC_CLIENT_SECRET", "")
OIDC_REDIRECT_URI = os.getenv("OIDC_REDIRECT_URI", "")
OIDC_MFA_ACR = os.getenv("OIDC_MFA_ACR", "")
if OIDC_DISCOVERY_URL and not all((
    OIDC_ISSUER, OIDC_CLIENT_ID, OIDC_CLIENT_SECRET, OIDC_REDIRECT_URI, OIDC_MFA_ACR,
)):
    raise ImproperlyConfigured("Configure the issuer, client, redirect URI and ACR for OIDC.")

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://127.0.0.1:6379/0")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True
CELERY_BROKER_CONNECTION_TIMEOUT = 3
CELERY_BEAT_SCHEDULE = {
    "dispatch-outbox": {"task": "apps.platform_core.tasks.publish_pending", "schedule": 15.0},
}

CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]
if DEBUG:
    CSRF_TRUSTED_ORIGINS += ["http://127.0.0.1:5173", "http://localhost:5173"]

PRIVATE_SCAN_EXECUTABLE = os.getenv("PRIVATE_SCAN_EXECUTABLE", "")
PRIVATE_STORAGE_BUCKET = os.getenv("PRIVATE_STORAGE_BUCKET", "")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
if PRIVATE_STORAGE_BUCKET:
    STORAGES["private"] = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": PRIVATE_STORAGE_BUCKET,
            "endpoint_url": os.getenv("PRIVATE_STORAGE_ENDPOINT") or None,
            "default_acl": None,
            "querystring_auth": True,
            "file_overwrite": False,
            "addressing_style": "path",
        },
    }
elif DEBUG:
    STORAGES["private"] = {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": os.getenv("PRIVATE_STORAGE_ROOT") or BASE_DIR / ".private-uploads"},
    }

PLATFORM_PRODUCT_SLUG = os.getenv("PLATFORM_PRODUCT_SLUG", "")
PLATFORM_PROVISIONING_KEY = os.getenv("PLATFORM_PROVISIONING_KEY", "")

FLOWENGINE_ADAPTERS = ("apps.crm.flow_adapter.register", "apps.journey.flow_adapter.register", "apps.portal.flow_adapter.register", "apps.campaigns.flow_adapter.register", "apps.procurement.flow_adapter.register", "apps.journey.periodic_adapter.register", "apps.journey.recurring.register")
CELERY_BEAT_SCHEDULE["flowengine-due"] = {
    "task": "apps.flowengine.tasks.run_due", "schedule": 15.0,
}
CONNECTOR_ENCRYPTION_KEY = os.getenv("CONNECTOR_ENCRYPTION_KEY", "")
SANDBOX_LEDGER_ENABLED = os.getenv("SANDBOX_LEDGER_ENABLED") == "1"
SANDBOX_COMMUNICATIONS_ENABLED = os.getenv("SANDBOX_COMMUNICATIONS_ENABLED") == "1"
CELERY_BEAT_SCHEDULE["scan-private-files"] = {"task": "apps.documents.tasks.scan_pending", "schedule": 60.0}
CELERY_BEAT_SCHEDULE["workflow-periodic-events"] = {"task": "apps.flowengine.schedule.generate_periodic_events", "schedule": 120.0}
CELERY_BEAT_SCHEDULE["sandbox-billing-occurrences"] = {"task": "apps.journey.recurring.emit_monthly_events", "schedule": 120.0}
