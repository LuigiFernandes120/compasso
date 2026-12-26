"""Troca o Admin padrão pelo do Compasso, mantendo a descoberta automática dos `admin.py`."""

from django.contrib.admin.apps import AdminConfig


class CompassoAdminConfig(AdminConfig):
    default_site = "apps.core.admin_site.CompassoAdminSite"
