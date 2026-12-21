"""
Comentários: as mesmas telas servem a qualquer alvo (composição, arquivo e, depois, tarefa).

Tudo é trocado por HTMX dentro de `components/comments.html`. A permissão é sempre a da
composição dona do alvo.
"""

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from . import services
from .models import Comment
from .permissions import Action, allowed_actions, require
from .selectors import comments_of

# Trecho da URL → tipo de alvo.
KINDS = {
    "composicao": Comment.TargetType.COMPOSITION,
    "arquivo": Comment.TargetType.ATTACHMENT,
    "tarefa": Comment.TargetType.TASK,
}
SLUGS = {target_type: slug for slug, target_type in KINDS.items()}

# Numa conversa longa só os últimos aparecem; os anteriores vêm com um clique.
VISIBLE_COMMENTS = 20


def _composition_of(user, target_type, target_id, action=Action.VIEW):
    """Composição dona do alvo; 404 se a pessoa não a vê, 403 se não pode agir."""
    _target, composition = services.resolve_target(target_type, target_id)
    require(user, action, composition)
    return composition


def _set_flags(comments, user, actions) -> None:
    for comment in comments:
        is_author = comment.author_id == user.pk
        comment.can_edit = is_author and Action.COMMENT in actions
        comment.can_delete = is_author or Action.MODERATE_COMMENTS in actions


def comments_panel(user, composition, target_type, target_id, *, show_all=False) -> dict:
    """Contexto de `components/comments.html`. Supõe que a pessoa vê `composition`."""
    found = comments_of(target_type, target_id)
    total = found.count()
    hidden = 0 if show_all else max(total - VISIBLE_COMMENTS, 0)
    comments = list(found[hidden:])
    actions = allowed_actions(user, composition)
    _set_flags(comments, user, actions)
    return {
        "comments": comments,
        "comment_total": total,
        "hidden_comments": hidden,
        "comment_kind": SLUGS[target_type],
        "comment_target_id": target_id,
        "can_comment": Action.COMMENT in actions,
        "comment_max_length": services.COMMENT_MAX_LENGTH,
    }


def _render_panel(request, composition, target_type, target_id, **extra):
    context = comments_panel(
        request.user, composition, target_type, target_id, show_all="todos" in request.GET
    )
    # Atualiza também o número no botão do cartão do arquivo, que fica fora do painel.
    context["update_counter"] = target_type == Comment.TargetType.ATTACHMENT
    return render(request, "components/comments.html", {**context, **extra})


def _render_comment(request, composition, comment):
    _set_flags([comment], request.user, allowed_actions(request.user, composition))
    return render(request, "projects/partials/comment.html", {"comment": comment})


@require_http_methods(["GET", "POST"])
@login_required
def comment_list(request, kind, target_pk):
    """GET mostra o painel do alvo; POST comenta e devolve o painel atualizado."""
    target_type = KINDS.get(kind)
    if target_type is None:
        raise Http404
    if request.method == "GET":
        composition = _composition_of(request.user, target_type, target_pk)
        return _render_panel(request, composition, target_type, target_pk)

    composition = _composition_of(request.user, target_type, target_pk, Action.COMMENT)
    body, extra = request.POST.get("body", ""), {}
    try:
        services.add_comment(target_type, target_pk, by=request.user, body=body)
    except services.CollaborationError as exc:
        # Devolve o que a pessoa digitou, para não perder o texto.
        extra = {"comment_error": str(exc), "comment_body": body}
    return _render_panel(request, composition, target_type, target_pk, **extra)


def _comment(pk) -> Comment:
    return get_object_or_404(Comment.objects.select_related("author__profile"), pk=pk)


def _own_comment(request, pk):
    """Comentário que a pessoa pode editar: visível (senão 404) e dela (senão 403)."""
    comment = _comment(pk)
    composition = _composition_of(
        request.user, comment.target_type, comment.target_id, Action.COMMENT
    )
    services.require_author(comment, request.user)
    return composition, comment


def _render_form(request, comment, *, body, error=""):
    context = {
        "comment": comment,
        "body": body,
        "error": error,
        "comment_max_length": services.COMMENT_MAX_LENGTH,
    }
    return render(request, "projects/partials/comment_form.html", context)


@require_http_methods(["GET", "POST"])
@login_required
def comment_detail(request, pk):
    """GET devolve o comentário (cancelar a edição); POST salva o texto novo."""
    if request.method == "GET":
        comment = _comment(pk)
        composition = _composition_of(request.user, comment.target_type, comment.target_id)
        return _render_comment(request, composition, comment)

    composition, comment = _own_comment(request, pk)
    body = request.POST.get("body", "")
    try:
        comment = services.edit_comment(comment, by=request.user, body=body)
    except services.CollaborationError as exc:
        return _render_form(request, comment, body=body, error=str(exc))
    return _render_comment(request, composition, comment)


@require_GET
@login_required
def comment_edit(request, pk):
    _composition, comment = _own_comment(request, pk)
    return _render_form(request, comment, body=comment.body)


@require_POST
@login_required
def comment_delete(request, pk):
    comment = _comment(pk)
    target_type, target_id = comment.target_type, comment.target_id
    composition = _composition_of(request.user, target_type, target_id)
    services.delete_comment(comment, by=request.user)
    return _render_panel(request, composition, target_type, target_id)
