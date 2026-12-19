"""Configurações usadas pelo pytest (ver [tool.pytest.ini_options])."""

import tempfile
from pathlib import Path

from .base import *

DEBUG = False

# MD5 é inseguro, mas deixa a criação de usuários nos testes muito mais rápida.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Uploads dos testes vão para uma pasta temporária, nunca para a mídia real.
MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="compasso-test-media-"))

# E-mails ficam em django.core.mail.outbox para inspeção nos testes.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Menos ruído na saída do pytest.
LOGGING["root"]["level"] = "WARNING"

# App com um modelo concreto para testar os modelos abstratos do core (sem migrations).
INSTALLED_APPS = [*INSTALLED_APPS, "apps.core.tests.testapp"]
