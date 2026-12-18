# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Ustawienia serwera ekranis.

Wszystko, co różni się między środowiskami, przychodzi ze zmiennych
środowiskowych (patrz deploy/.env.example). Wartości domyślne pozwalają
uruchomić serwer lokalnie na SQLite bez Redisa (zadania Celery wykonują się
wtedy synchronicznie).
"""

import os
import sys
import tempfile
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SECRET_KEY = os.environ.get("EKRANIS_SECRET_KEY", "dev-insecure-key-change-me")
DEBUG = env_bool("EKRANIS_DEBUG", True)
ALLOWED_HOSTS = env_list("EKRANIS_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")
CSRF_TRUSTED_ORIGINS = env_list("EKRANIS_CSRF_TRUSTED_ORIGINS")

if not DEBUG and SECRET_KEY == "dev-insecure-key-change-me":
    raise RuntimeError("Ustaw EKRANIS_SECRET_KEY w środowisku produkcyjnym.")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "devices",
    "library",
    "playlists",
    "api",
    "notifications",
    "panel",
]

LOGIN_URL = "panel:login"
LOGIN_REDIRECT_URL = "panel:dashboard"
LOGOUT_REDIRECT_URL = "panel:login"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "panel.middleware.LanguageMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "ekranis.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "panel.context_processors.panel",
                "panel.context_processors.branding",
            ],
        },
    },
]

WSGI_APPLICATION = "ekranis.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        env="EKRANIS_DATABASE_URL",
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

# Języki panelu. Teksty źródłowe są po polsku, tłumaczenia w locale/ (manage.py update_translations).
# EKRANIS_LANGUAGE: język domyślny serwera (strona logowania bez preferencji w przeglądarce, e-maile, użytkownicy
# bez własnego wyboru). Każdy użytkownik może wybrać swój język w menu panelu.
LANGUAGES = [("pl", "Polski"), ("en", "English")]
LANGUAGE_CODE = os.environ.get("EKRANIS_LANGUAGE", "pl").strip().lower() or "pl"
if LANGUAGE_CODE not in dict(LANGUAGES):
    raise RuntimeError(f"EKRANIS_LANGUAGE: nieznany język {LANGUAGE_CODE!r} (dostępne: pl, en).")
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_NAME = "ekranis_language"
LANGUAGE_COOKIE_AGE = 365 * 24 * 3600
TIME_ZONE = os.environ.get("EKRANIS_TIME_ZONE", "Europe/Warsaw")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = Path(os.environ.get("EKRANIS_STATIC_ROOT", BASE_DIR / "staticfiles"))
# Na serwerze (bez DEBUG) nazwy plików statycznych zawierają skrót treści (panel.3f9a….css): po aktualizacji
# przeglądarka zawsze pobiera nowy CSS/JS, bez Ctrl+F5. Wymaga collectstatic (robi go start kontenera app).
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
                    else "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Za nginxem: ufamy nagłówkom proxy (X-Forwarded-Proto, X-Real-IP).
EKRANIS_BEHIND_PROXY = env_bool("EKRANIS_BEHIND_PROXY", False)
if EKRANIS_BEHIND_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAdminUser"],
    "DEFAULT_THROTTLE_RATES": {"enroll": os.environ.get("EKRANIS_ENROLL_RATE", "30/hour")},
    "UNAUTHENTICATED_USER": None,
}

# --- Ekranis ---------------------------------------------------------------

# Adres serwera widziany przez ekrany (trafia do pliku enroll i manifestu).
EKRANIS_PUBLIC_URL = os.environ.get("EKRANIS_PUBLIC_URL", "http://localhost:8000").rstrip("/")
# Nazwa produktu w panelu, e-mailach i panelu technicznym; adres repozytorium (AGPL: link „Kod źródłowy”);
# kontakt podawany użytkownikom w pomocy, np. „helpdesk@firma.pl, wew. 123”.
EKRANIS_PRODUCT_NAME = os.environ.get("EKRANIS_PRODUCT_NAME", "Ekranis")
# Link „Kod źródłowy” w stopce (AGPL §13). Zmieniona wersja panelu powinna wskazywać własne repozytorium.
EKRANIS_SOURCE_URL = os.environ.get("EKRANIS_SOURCE_URL") or "https://github.com/cyryllo/Ekranis"
EKRANIS_SUPPORT_CONTACT = os.environ.get("EKRANIS_SUPPORT_CONTACT", "")

# Magazyn plików nazwanych po sha256 (ten katalog eksportuje NFS).
EKRANIS_MEDIA_STORE = Path(os.environ.get("EKRANIS_MEDIA_STORE", BASE_DIR / "var" / "media"))
# Pliki w trakcie wgrywania; musi być na tym samym systemie plików co magazyn.
EKRANIS_INCOMING_DIR = Path(os.environ.get("EKRANIS_INCOMING_DIR", EKRANIS_MEDIA_STORE.parent / "incoming"))

# Zrzuty ekranów (ostatni dla każdego urządzenia, zmniejszony do JPEG).
EKRANIS_SCREENSHOT_DIR = Path(os.environ.get("EKRANIS_SCREENSHOT_DIR", EKRANIS_MEDIA_STORE.parent / "screenshots"))
# Miniatury materiałów do panelu (poza magazynem mediów; można je odtworzyć: manage.py make_thumbnails).
EKRANIS_THUMB_DIR = Path(os.environ.get("EKRANIS_THUMB_DIR", EKRANIS_MEDIA_STORE.parent / "thumbs"))
# Zlecenia kopii zapasowych dla hosta i ich wyniki (deploy/host/backup_control.py); bez sekretów.
EKRANIS_BACKUP_CONTROL_DIR = Path(os.environ.get("EKRANIS_BACKUP_CONTROL_DIR",
                                                 EKRANIS_MEDIA_STORE.parent / "backup-control"))
# Repozytorium APT agenta (devices/apt_repo.py): katalog serwowany przez nginx pod /apt/, klucz podpisu
# (sekret, w kopii zapasowej konfiguracji) i paczki zbudowane w obrazie serwera z kodu agenta.
EKRANIS_APT_DIR = Path(os.environ.get("EKRANIS_APT_DIR", EKRANIS_MEDIA_STORE.parent / "apt"))
EKRANIS_APT_KEY_DIR = Path(os.environ.get("EKRANIS_APT_KEY_DIR", EKRANIS_MEDIA_STORE.parent / "apt-key"))
EKRANIS_AGENT_DEB_DIR = Path(os.environ.get("EKRANIS_AGENT_DEB_DIR", "/app/agent-dist"))
# Skrypty instalacyjne agenta wbudowywane w skrypt pobierany z panelu (devices/install_script.py):
# w obrazie kopiowane przy budowie, w środowisku deweloperskim brane z katalogu agent/ obok serwera.
_AGENT_INSTALL_FALLBACK = BASE_DIR.parent / "agent" / "install"
EKRANIS_AGENT_INSTALL_DIR = Path(os.environ.get(
    "EKRANIS_AGENT_INSTALL_DIR",
    "/app/agent-install" if Path("/app/agent-install").is_dir() else _AGENT_INSTALL_FALLBACK))
EKRANIS_SCREENSHOT_MAX_BYTES = int(os.environ.get("EKRANIS_SCREENSHOT_MAX_BYTES", str(2 * 1024 * 1024)))
# Średnia jasność poniżej tego progu (0–255) przy grającym odtwarzaczu = podejrzenie czarnego obrazu.
EKRANIS_BLACK_THRESHOLD = float(os.environ.get("EKRANIS_BLACK_THRESHOLD", "8"))

# NFS: serwer tylko zapisuje plik eksportów; na hoście zmiany wprowadza
# deploy/host/apply-exports.sh (uruchamiany przez jednostkę .path systemd).
EKRANIS_NFS_ENABLED = env_bool("EKRANIS_NFS_ENABLED", False)
EKRANIS_NFS_EXPORT_PATH = os.environ.get("EKRANIS_NFS_EXPORT_PATH", "/srv/ekranis/media")
EKRANIS_NFS_EXPORT_OPTIONS = os.environ.get("EKRANIS_NFS_EXPORT_OPTIONS", "ro,root_squash,no_subtree_check")
EKRANIS_NFS_EXPORTS_FILE = Path(
    os.environ.get("EKRANIS_NFS_EXPORTS_FILE", BASE_DIR / "var" / "exports" / "ekranis.exports")
)
# Ścieżka, pod którą Pi montuje udział (trafia do manifestu).
EKRANIS_NFS_MOUNT_PATH = os.environ.get("EKRANIS_NFS_MOUNT_PATH", "/mnt/ekranis/media")
# Adres serwera NFS dla ekranów; puste = host z EKRANIS_PUBLIC_URL. Ustaw, gdy panel jest za reverse proxy
# na innej maszynie (adres panelu wskazuje wtedy proxy, a pliki leżą na serwerze Ekranis).
EKRANIS_NFS_HOST = os.environ.get("EKRANIS_NFS_HOST", "").strip()

# Pliki wysyła nginx (X-Accel-Redirect); bez nginxa wysyła je Django (tylko dev).
EKRANIS_USE_X_ACCEL = env_bool("EKRANIS_USE_X_ACCEL", False)
EKRANIS_X_ACCEL_PREFIX = os.environ.get("EKRANIS_X_ACCEL_PREFIX", "/protected/")

EKRANIS_HEARTBEAT_INTERVAL = int(os.environ.get("EKRANIS_HEARTBEAT_INTERVAL", "60"))
EKRANIS_OFFLINE_AFTER_SECONDS = int(os.environ.get("EKRANIS_OFFLINE_AFTER_SECONDS", "300"))
EKRANIS_ENROLL_TOKEN_TTL_DAYS = int(os.environ.get("EKRANIS_ENROLL_TOKEN_TTL_DAYS", "7"))
EKRANIS_AUTO_APPROVE = env_bool("EKRANIS_AUTO_APPROVE", False)
EKRANIS_DEFAULT_IMAGE_DURATION = int(os.environ.get("EKRANIS_DEFAULT_IMAGE_DURATION", "10"))
EKRANIS_HEARTBEAT_RETENTION_DAYS = int(os.environ.get("EKRANIS_HEARTBEAT_RETENTION_DAYS", "30"))
# Pliki bez wpisu w bazie (usunięte materiały, ich miniatury i wersje filmów) kasujemy po tylu godzinach od wykrycia.
EKRANIS_ORPHAN_GRACE_HOURS = int(os.environ.get("EKRANIS_ORPHAN_GRACE_HOURS", "48"))
# Certyfikat wewnętrznego CA (PEM) dołączany do pliku enroll, żeby Pi ufało serwerowi.
EKRANIS_CA_PEM_FILE = os.environ.get("EKRANIS_CA_PEM_FILE", "")

# --- Celery ----------------------------------------------------------------

CELERY_BROKER_URL = os.environ.get("EKRANIS_REDIS_URL", "") or "memory://"
CELERY_TASK_ALWAYS_EAGER = not os.environ.get("EKRANIS_REDIS_URL")
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_ROUTES = {"library.tasks.*": {"queue": "media"}}
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "cleanup-heartbeats": {"task": "devices.tasks.cleanup_heartbeats", "schedule": 6 * 3600},
    "refresh-nfs-exports": {"task": "devices.tasks.refresh_nfs_exports", "schedule": 600},
    "evaluate-alerts": {"task": "notifications.tasks.evaluate_alerts", "schedule": 60},
    "cleanup-storage": {"task": "library.tasks.cleanup_storage", "schedule": 6 * 3600},
}

# Poczta: ustawienia SMTP są w panelu (Ustawienia → Powiadomienia e-mail). Tu tylko silnik
# wysyłki; w testach podmieniany na pamięć (locmem), żeby nic nie wychodziło na zewnątrz.
EKRANIS_MAIL_BACKEND = os.environ.get("EKRANIS_MAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("EKRANIS_LOG_LEVEL", "INFO")},
}

# Testy (manage.py test) nie zależą od środowiska, w którym się je uruchamia, np. od .env kontenera
# produkcyjnego: zadania wykonują się od razu, pliki serwuje Django, poczta zostaje w pamięci,
# a nic nie trafia do prawdziwych katalogów danych ani pliku eksportów NFS.
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
if TESTING:
    _TEST_DATA = Path(tempfile.mkdtemp(prefix="ekranis-test-data-"))
    CELERY_BROKER_URL = "memory://"
    CELERY_TASK_ALWAYS_EAGER = True
    EKRANIS_USE_X_ACCEL = False
    EKRANIS_MAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    EKRANIS_MEDIA_STORE = _TEST_DATA / "media"
    EKRANIS_INCOMING_DIR = _TEST_DATA / "incoming"
    EKRANIS_SCREENSHOT_DIR = _TEST_DATA / "screenshots"
    EKRANIS_THUMB_DIR = _TEST_DATA / "thumbs"
    EKRANIS_BACKUP_CONTROL_DIR = _TEST_DATA / "backup-control"
    EKRANIS_NFS_EXPORTS_FILE = _TEST_DATA / "exports" / "ekranis.exports"
    EKRANIS_APT_DIR = _TEST_DATA / "apt"
    EKRANIS_APT_KEY_DIR = _TEST_DATA / "apt-key"
    EKRANIS_AGENT_DEB_DIR = _TEST_DATA / "agent-dist"
    EKRANIS_BEHIND_PROXY = False
    STORAGES["staticfiles"]["BACKEND"] = "django.contrib.staticfiles.storage.StaticFilesStorage"
    SECURE_PROXY_SSL_HEADER = None
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
    # Testy zawsze z aktualnymi tłumaczeniami: .po kompilowane do katalogu tymczasowego.
    LANGUAGE_CODE = "pl"
    from ekranis.i18n import compile_dir as _compile_translations
    _compile_translations(BASE_DIR / "locale", _TEST_DATA / "locale")
    LOCALE_PATHS = [_TEST_DATA / "locale"]
