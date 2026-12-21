"""
Lixeira geral (`/lixeira/`): lista, restaura e apaga de vez os itens excluídos.

As telas só conhecem o registro `core.trash.registry`; quem vê e restaura cada tipo de
item é decidido pelo app dono do modelo. Assim, os modelos das próximas fases aparecem
aqui só por se registrarem.
"""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import ProtectedError, RestrictedError
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .pagination import paginate
from .trash import RETENTION_DAYS, registry

# Palavra digitada para confirmar a exclusão definitiva, que não tem volta.
CONFIRM_WORD = "EXCLUIR"


@require_GET
@login_required
def trash_list(request):
    # Os itens vêm de tabelas diferentes, então a ordenação conjunta é feita em memória.
    # O volume é pequeno: só o que a própria pessoa excluiu nos últimos 30 dias.
    items = [
        {
            "entry": entry,
            "object": obj,
            "expires_at": obj.deleted_at + timedelta(days=RETENTION_DAYS),
        }
        for entry in registry.entries()
        for obj in entry.queryset_for(request.user)
    ]
    items.sort(key=lambda item: item["object"].deleted_at, reverse=True)
    return render(
        request,
        "core/trash.html",
        {"page_obj": paginate(request, items), "retention_days": RETENTION_DAYS},
    )


def _trashed_or_404(user, key, pk):
    """
    Item da lixeira que o usuário pode restaurar. Tipo desconhecido, item vivo ou de outra
    pessoa → 404, sem dizer qual foi o motivo.
    """
    entry = registry.get_by_key(key)
    if entry is None:
        raise Http404
    obj = entry.queryset_for(user).filter(pk=pk).first()
    if obj is None or not entry.can_restore(user, obj):
        raise Http404
    return entry, obj


@require_POST
@login_required
def trash_restore(request, key, pk):
    entry, obj = _trashed_or_404(request.user, key, pk)
    entry.restore(obj, request.user)
    messages.success(request, _("“%(name)s” foi restaurado.") % {"name": obj})
    return redirect("core:trash")


@require_http_methods(["GET", "POST"])
@login_required
def trash_purge(request, key, pk):
    """Confirmação forte: a pessoa precisa digitar EXCLUIR (conferido no servidor)."""
    entry, obj = _trashed_or_404(request.user, key, pk)
    error = ""
    if request.method == "POST":
        if request.POST.get("confirm", "").strip().upper() == CONFIRM_WORD:
            name = str(obj)
            try:
                obj.hard_delete()
            except (ProtectedError, RestrictedError):
                messages.error(
                    request,
                    _("“%(name)s” está em uso por outros registros e não pode ser apagado.")
                    % {"name": name},
                )
            else:
                messages.success(
                    request, _("“%(name)s” foi excluído definitivamente.") % {"name": name}
                )
            return redirect("core:trash")
        error = _("Digite %(word)s para confirmar.") % {"word": CONFIRM_WORD}
    return render(
        request,
        "core/trash_purge.html",
        {"entry": entry, "object": obj, "error": error, "confirm_word": CONFIRM_WORD},
    )
