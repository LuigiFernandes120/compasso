"""Admin da plataforma: identidade visual e painel de métricas gerais (D-010)."""

import os
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.template.defaultfilters import filesizeformat
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

RECENT_DAYS = 30


def media_size() -> int:
    """Bytes ocupados em `MEDIA_ROOT`. Lê o disco: inclui o que não está mais no banco."""
    total = 0
    for folder, _folders, files in os.walk(settings.MEDIA_ROOT):
        for name in files:
            try:
                total += (Path(folder) / name).stat().st_size
            except FileNotFoundError:
                continue  # apagado durante a contagem
    return total


def platform_metrics() -> list[dict]:
    """
    Cartões do painel, com uma consulta cada. Só totais: nada aqui identifica alguém.

    Os imports são locais porque o site do Admin é criado antes de os modelos carregarem.
    """
    from apps.accounts.models import User
    from apps.compositions.models import Composition
    from apps.notifications.models import Notification
    from apps.profiles.selectors import public_artists
    from apps.releases.models import Release
    from apps.streaming.models import ImportBatch

    since = timezone.now() - timedelta(days=RECENT_DAYS)
    recent = _("últimos %(days)d dias") % {"days": RECENT_DAYS}
    cards = [
        (_("Usuários ativos"), User.objects.filter(is_active=True).count(), ""),
        (
            _("Usuários novos"),
            # Quem se cadastrou e já excluiu a conta não conta como novo.
            User.objects.filter(is_active=True, date_joined__gte=since).count(),
            recent,
        ),
        (_("Composições"), Composition.objects.count(), _("fora da lixeira")),
        (_("Lançamentos"), Release.objects.count(), _("fora da lixeira")),
        (_("Perfis públicos"), public_artists().count(), ""),
        (_("Arquivos"), filesizeformat(media_size()), _("espaço em disco")),
        (_("Importações"), ImportBatch.objects.filter(created_at__gte=since).count(), recent),
        (_("Notificações não lidas"), Notification.objects.filter(read_at=None).count(), ""),
    ]
    return [{"label": label, "value": value, "hint": hint} for label, value, hint in cards]


class CompassoAdminSite(admin.AdminSite):
    site_header = _("Compasso — Administração")
    site_title = _("Compasso — Administração")
    index_title = _("Painel da plataforma")
    index_template = "admin/compasso_index.html"

    def index(self, request, extra_context=None):
        # Só na página inicial, e não em `each_context`: ele roda em todas as telas.
        return super().index(request, {"metrics": platform_metrics(), **(extra_context or {})})
