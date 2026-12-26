"""
Configurações comuns a todos os ambientes do Compasso.

Os valores sensíveis ou que mudam por máquina vêm do arquivo `.env` (lido com
django-environ). Os módulos `dev`, `prod` e `test` importam tudo daqui e só
sobrescrevem o que for específico do ambiente.
"""

from pathlib import Path

import environ

# config/settings/base.py -> raiz do repositório (três níveis acima).
BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, []),
    TIME_ZONE=(str, "America/Manaus"),
    MEDIA_ROOT=(str, ""),
    EMAIL_BACKEND=(str, "django.core.mail.backends.console.EmailBackend"),
)
# O .env é opcional (no CI as variáveis vêm do ambiente); se existir, é lido aqui.
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# --- Aplicações --------------------------------------------------------------

DJANGO_APPS = [
    # O Admin do Django com o site do Compasso (painel de métricas e identidade visual).
    "apps.core.admin_config.CompassoAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # ArrayField, unaccent e outros recursos exclusivos do PostgreSQL.
    "django.contrib.postgres",
]

THIRD_PARTY_APPS = [
    "django_htmx",
    "crispy_forms",
    "crispy_bootstrap5",
]

# Os 11 apps do domínio (D-074). `accounts` vem primeiro porque define o User.
LOCAL_APPS = [
    "apps.accounts",
    "apps.core",
    "apps.profiles",
    "apps.projects",
    "apps.compositions",
    "apps.workflow",
    "apps.releases",
    "apps.streaming",
    "apps.rights",
    "apps.finance",
    "apps.notifications",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # No começo, para valer também nas respostas dos middlewares abaixo (413, redirecionamentos).
    "apps.core.middleware.RobotsMiddleware",
    "apps.core.middleware.ContentSecurityPolicyMiddleware",
    # Antes do CSRF, que lê o corpo inteiro da requisição para achar o token.
    "apps.core.middleware.UploadLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    # Ativa a tradução conforme LANGUAGE_CODE/Accept-Language (precisa vir após sessões).
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Disponibiliza `request.htmx` para as views decidirem entre página inteira e parcial.
    "django_htmx.middleware.HtmxMiddleware",
    # Leva quem ainda não concluiu o primeiro acesso ao assistente (precisa de request.user).
    "apps.accounts.middleware.OnboardingMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Templates globais (base.html etc.); os de cada app ficam em apps/<app>/templates/.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Menu lateral e alvo da busca do topo (apps/core/navigation.py).
                "apps.core.context_processors.navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Banco de dados ----------------------------------------------------------

# Ex.: postgres://compasso:compasso@127.0.0.1:5433/compasso (DA-001: porta 5433).
DATABASES = {"default": env.db("DATABASE_URL")}
# As consultas daqui são curtas: compilá-las (JIT) custava até 80 ms, contra 4 ms para
# executá-las (docs/desempenho.md, DA-150).
DATABASES["default"].setdefault("OPTIONS", {})["options"] = "-c jit=off"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Autenticação ------------------------------------------------------------

# Definido antes da primeira migration: trocar o modelo de usuário depois é doloroso.
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Tela de login própria (fase 02; substitui o login do Admin da DA-004).
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

# Links de redefinição de senha valem 1 dia (o padrão do Django é 3 dias).
PASSWORD_RESET_TIMEOUT = 60 * 60 * 24

# --- Cache ------------------------------------------------------------------

# Cache em memória do processo: guarda os contadores do limite de tentativas de login
# (apps/accounts/throttle.py). Suficiente para o uso local com um só processo; com
# vários processos seria preciso um cache compartilhado (DA-016).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "compasso-default",
    }
}

# --- Internacionalização -----------------------------------------------------

LANGUAGE_CODE = "pt-br"
TIME_ZONE = env("TIME_ZONE")
USE_I18N = True
USE_TZ = True
# Formata números como 1.234,56 nos templates (padrão brasileiro, D-062).
USE_THOUSAND_SEPARATOR = True
LOCALE_PATHS = [BASE_DIR / "locale"]

# --- Arquivos estáticos e de mídia -------------------------------------------

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Arquivos enviados ficam FORA do repositório (pasta irmã), para nunca irem ao git.
# Não há MEDIA_URL servida: arquivos só saem por view autenticada (D-072).
MEDIA_ROOT = Path(env("MEDIA_ROOT") or BASE_DIR.parent / "compasso_media")

# Versão dos termos de uso e da política, gravada no aceite. Mude ao alterar os textos.
TERMS_VERSION = "1.0"

# Limite por arquivo anexado (D-024). Conferido no cabeçalho da requisição, por
# apps.core.middleware.UploadLimitMiddleware, e de novo no arquivo recebido.
MAX_UPLOAD_BYTES = 100 * 1024 * 1024
# Acima de 5 MB o arquivo é recebido em disco temporário, não na memória.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
# Dono lê e grava, grupo só lê, demais usuários da máquina não acessam.
FILE_UPLOAD_PERMISSIONS = 0o640

# --- Formulários -------------------------------------------------------------

CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# --- E-mail ------------------------------------------------------------------

EMAIL_BACKEND = env("EMAIL_BACKEND")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Compasso <nao-responda@compasso.local>")

# --- Logging -----------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        # Evita duplicar mensagens do Django, que já passam pelo logger raiz.
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
