"""Configurações de desenvolvimento local."""

from .base import *

DEBUG = True
ALLOWED_HOSTS = ALLOWED_HOSTS or ["127.0.0.1", "localhost"]

# E-mails (convites, recuperação de senha) aparecem no terminal do runserver.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
