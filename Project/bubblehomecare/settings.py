import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "").strip()
OPENAI_CHAT_MODEL = os.environ.get("OPENAI_CHAT_MODEL", "gpt-5.4-mini").strip() or "gpt-5.4-mini"
CHAT_SUPPORT_PHONE = os.environ.get("CHAT_SUPPORT_PHONE", "").strip()
if DEBUG:
    SECRET_KEY = "django-insecure-local-development-only"
else:
    SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]"
    ).split(",")
    if host.strip()
]

ROOT_URLCONF = "bubblehomecare.urls"
WSGI_APPLICATION = "bubblehomecare.wsgi.application"
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
    }
]

LANGUAGE_CODE = "ko"
TIME_ZONE = "Asia/Seoul"

# Visit dates are stored in Seoul local time. Audit timestamps are stored in UTC.
USE_TZ = False
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "django.contrib.sessions", "bookings", "operations"]
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

if os.environ.get("BOOKING_DB_URL") and not os.environ.get("BOOKING_DB_NAME"):
    raise ImproperlyConfigured("Set BOOKING_DB_NAME, BOOKING_DB_HOST and BOOKING_DB_PORT for MySQL.")

if os.environ.get("BOOKING_DB_NAME"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ["BOOKING_DB_NAME"],
            "HOST": os.environ.get("BOOKING_DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("BOOKING_DB_PORT", "3306"),
            "USER": os.environ.get("BOOKING_DB_USER", "bubble_home_care"),
            "PASSWORD": os.environ.get("BOOKING_DB_PASSWORD", ""),
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "OPTIONS": {"transaction_mode": "IMMEDIATE"},
        }
    }

BOOKING_PHOTO_DIR = Path(os.environ.get("BOOKING_PHOTO_DIR", BASE_DIR / "private-booking-photos"))
BOOKING_PHOTO_MAX_COUNT = int(os.environ.get("BOOKING_PHOTO_MAX_COUNT", "5"))
BOOKING_PHOTO_MAX_BYTES = int(os.environ.get("BOOKING_PHOTO_MAX_BYTES", "5000000"))
BOOKING_PHOTO_FORMATS = {
    value.strip().lower()
    for value in os.environ.get("BOOKING_PHOTO_FORMATS", "jpeg,png").split(",")
}
BOOKING_LOOKUP_MAX_PER_MINUTE = int(os.environ.get("BOOKING_LOOKUP_MAX_PER_MINUTE", "10"))
BOOKING_MAX_REQUEST_BYTES = int(os.environ.get("BOOKING_MAX_REQUEST_BYTES", "105906176"))
DATA_UPLOAD_MAX_NUMBER_FILES = int(os.environ.get("BOOKING_MAX_PARTS", "32"))

TMAP_WEB_APP_KEY = os.environ.get("TMAP_WEB_APP_KEY", "").strip()
TMAP_REST_APP_KEY = os.environ.get("TMAP_REST_APP_KEY", "").strip()
if DEBUG and not TMAP_WEB_APP_KEY:
    local_tmap_key = BASE_DIR.parent / ".local-booking" / "tmap-web-app-key"
    if local_tmap_key.is_file():
        TMAP_WEB_APP_KEY = local_tmap_key.read_text(encoding="utf-8").strip()
if DEBUG and not TMAP_REST_APP_KEY:
    local_tmap_rest_key = BASE_DIR.parent / ".local-booking" / "tmap-rest-app-key"
    if local_tmap_rest_key.is_file():
        TMAP_REST_APP_KEY = local_tmap_rest_key.read_text(encoding="utf-8").strip()
