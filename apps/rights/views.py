"""Telas de direitos: aba da composição, formulário da divisão e "Meus direitos"."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.compositions.models import Composition
from apps.core.pagination import paginate
from apps.profiles.forms import ParticipantForm
from apps.projects.permissions import Action, can, require

from . import services
from .forms import MAX_ROWS, PREFIX, ShareForm, ShareFormSet, SplitForm
from .models import RightsSplit
from .selectors import history, shares_of

KINDS = {"autoral": RightsSplit.Kind.AUTHORSHIP, "fonograma": RightsSplit.Kind.MASTER}
SLUGS = {kind: slug for slug, kind in KINDS.items()}
FIRST_ROWS = 2


def _composition(request, pk) -> Composition:
    """Composição em que a pessoa edita direitos: 404 se não a vê, 403 se só vê."""
    composition = get_object_or_404(Composition.objects.visible_to(request.user), pk=pk)
    require(request.user, Action.EDIT_RIGHTS, composition)
    return composition


def _split(request, pk, split_pk) -> tuple[Composition, RightsSplit]:
    composition = _composition(request, pk)
    return composition, get_object_or_404(composition.rights_splits, pk=split_pk)


def _tab(composition):
    return redirect("compositions:tab", composition.pk, "direitos")


# --- Aba -------------------------------------------------------------------------------


def tab_context(request, composition) -> dict:
    splits = history(composition)
    today = timezone.localdate()
    by_pk = {split.pk: split for split in splits}
    cards = []
    for slug, kind in KINDS.items():
        current = services.split_for(composition, kind, today)
        # O da lista já traz as participações carregadas.
        cards.append((slug, kind.label, by_pk.get(current.pk) if current else None))
    can_edit = can(request.user, Action.EDIT_RIGHTS, composition)
    return {
        "composition": composition,
        "cards": cards,
        "splits": splits,
        "can_edit": can_edit,
        "without_account": _without_account(splits, request.user) if can_edit else [],
    }


def _without_account(splits, user) -> list[str]:
    """Titulares com e-mail e sem conta, em divisões já enviadas (só os cadastrados por `user`)."""
    names = {
        share.participant.name
        for split in splits
        if split.status in (RightsSplit.Status.ACTIVE, RightsSplit.Status.PENDING)
        for share in split.shares.all()
        if share.participant.email
        and not share.participant.user_id
        and share.participant.created_by_id == user.pk
    }
    return sorted(names)


# --- Formulário ------------------------------------------------------------------------


def _formset(request, composition, kind, shares=()):
    kwargs = {
        "prefix": PREFIX,
        "form_kwargs": {"user": request.user, "composition": composition, "kind": kind},
    }
    if request.method == "POST":
        return ShareFormSet(request.POST, **kwargs)
    formset = ShareFormSet(
        initial=[
            {
                "participant": share.participant_id,
                "role": share.role,
                "percentage": share.percentage,
            }
            for share in shares
        ],
        **kwargs,
    )
    formset.extra = len(shares) or FIRST_ROWS
    return formset


def _split_form(request, composition, kind, *, split=None, base=None):
    """Criar (`split=None`, copiando `base`, se houver) ou editar um rascunho."""
    source = split or base
    shares = list(source.shares.all()) if source else []
    initial = {"effective_from": split.effective_from if split else timezone.localdate()}
    form = SplitForm(request.POST if request.method == "POST" else None, initial=initial)
    formset = _formset(request, composition, kind, shares)
    error = ""
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        start = form.cleaned_data["effective_from"]
        try:
            # Uma transação só: se o envio for recusado, o rascunho também não é gravado, e
            # a tela volta com o que foi digitado.
            with transaction.atomic():
                if split:
                    saved = services.update_draft(split, start, formset.shares(), request.user)
                else:
                    saved = services.create_draft(
                        composition, kind, start, formset.shares(), request.user
                    )
                if "submit" in request.POST:
                    saved = services.submit_split(saved, request.user)
        except services.RightsError as exc:
            error = str(exc)
        else:
            messages.success(request, _saved_message(saved))
            return _tab(composition)
    return render(
        request,
        "rights/split_form.html",
        {
            "composition": composition,
            "form": form,
            "formset": formset,
            "error": error,
            "kind_label": kind.label,
            "kind_slug": SLUGS[kind],
            "split": split,
            "copied": bool(base),
            "participant_form": ParticipantForm(),
        },
    )


def _saved_message(split: RightsSplit) -> str:
    if split.status == RightsSplit.Status.ACTIVE:
        return _("Divisão ativa: nenhum participante precisa aceitar.")
    if split.status == RightsSplit.Status.PENDING:
        return _("Divisão enviada. Ela passa a valer quando todos com conta aceitarem.")
    return _("Rascunho salvo.")


@login_required
def split_create(request, pk, kind):
    composition = _composition(request, pk)
    if kind not in KINDS:
        raise Http404
    kind = RightsSplit.Kind(KINDS[kind])
    # Mudar a divisão é criar outra: começa pela que vale hoje.
    base = services.split_for(composition, kind, timezone.localdate())
    return _split_form(request, composition, kind, base=base)


@login_required
def split_edit(request, pk, split_pk):
    composition, split = _split(request, pk, split_pk)
    if not split.is_draft:
        messages.error(request, _("Só rascunhos podem ser alterados. Crie uma nova divisão."))
        return _tab(composition)
    return _split_form(request, composition, RightsSplit.Kind(split.kind), split=split)


@require_GET
@login_required
def share_row(request, pk, kind):
    """Linha nova do formulário (HTMX) e o contador do formset, já somado."""
    composition = _composition(request, pk)
    if kind not in KINDS:
        raise Http404
    try:
        index = int(request.GET.get(f"{PREFIX}-TOTAL_FORMS", ""))
    except ValueError as exc:
        raise Http404 from exc
    if not 0 <= index < MAX_ROWS:
        raise Http404
    row = ShareForm(
        prefix=f"{PREFIX}-{index}",
        user=request.user,
        composition=composition,
        kind=KINDS[kind],
        use_required_attribute=False,
    )
    return render(request, "rights/partials/share_row.html", {"row": row, "total": index + 1})


def _action(request, pk, split_pk, action, message):
    composition, split = _split(request, pk, split_pk)
    try:
        result = action(split, request.user)
    except services.RightsError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, message or _saved_message(result))
    return _tab(composition)


@require_POST
@login_required
def split_submit(request, pk, split_pk):
    return _action(request, pk, split_pk, services.submit_split, "")


@require_POST
@login_required
def split_withdraw(request, pk, split_pk):
    message = _("Envio retirado. A divisão voltou a ser um rascunho.")
    return _action(request, pk, split_pk, services.withdraw_split, message)


@require_POST
@login_required
def split_delete(request, pk, split_pk):
    return _action(request, pk, split_pk, services.delete_draft, _("Rascunho excluído."))


# --- Meus direitos ---------------------------------------------------------------------


@require_GET
@login_required
def overview(request):
    page_obj = paginate(request, shares_of(request.user))
    # O título aparece para o titular; o link, só para quem vê a composição.
    visible = set(
        Composition.objects.visible_to(request.user)
        .filter(pk__in=[share.split.composition_id for share in page_obj.object_list])
        .values_list("pk", flat=True)
    )
    return render(request, "rights/overview.html", {"page_obj": page_obj, "visible": visible})


@require_POST
@login_required
def share_respond(request, pk):
    share = get_object_or_404(shares_of(request.user), pk=pk)
    answer = request.POST.get("answer")
    if answer not in ("accept", "decline"):
        raise Http404
    try:
        share = services.respond_share(share, request.user, answer == "accept")
    except services.RightsError as exc:
        messages.error(request, str(exc))
    else:
        if answer == "decline":
            messages.info(request, _("Participação recusada. A divisão voltou para revisão."))
        elif share.split.status == RightsSplit.Status.ACTIVE:
            messages.success(request, _("Participação aceita. A divisão está ativa."))
        else:
            messages.success(request, _("Participação aceita. Faltam outras respostas."))
    return redirect("rights:overview")
