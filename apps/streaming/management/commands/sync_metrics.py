"""
Lista os provedores de métricas e quais estão configurados.

    python manage.py sync_metrics

Ainda não busca nada: nenhuma integração real existe (docs/integracoes.md).
"""

from django.core.management.base import BaseCommand

from apps.streaming.providers.registry import all_providers


class Command(BaseCommand):
    help = "Lista os provedores de métricas de streaming (nenhum busca dados ainda)."

    def handle(self, *args, **options):
        providers = all_providers()
        for provider in providers:
            state = "configurado" if provider.is_configured() else "não configurado"
            self.stdout.write(f"{provider.display_name} ({provider.slug}): {state}")
        configured = sum(provider.is_configured() for provider in providers)
        if not configured:
            self.stdout.write("Nenhum provedor configurado.")
        else:
            self.stdout.write(
                f"{configured} provedor(es) configurado(s), mas a sincronização ainda não existe."
            )
