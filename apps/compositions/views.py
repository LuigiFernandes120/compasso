"""
Telas de composições: lista, formulário, detalhe com abas, letra e créditos.

Todo acesso passa por `_composition`, que aplica `visible_to` (404 para quem não vê) e
`require` (403 para quem vê mas não pode agir). As seções e os créditos são sempre
buscados **dentro** da composição já autorizada, nunca só pelo id da URL.
"""

import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.utils.text import Truncator
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST, require_safe
from django.views.decorators.vary import vary_on_headers

from apps.core.forms import post_data
from apps.core.http import ranged_file_response
from apps.core.pagination import paginate
from apps.profiles.forms import ParticipantForm
from apps.projects.comment_views import comments_panel
from apps.projects.models import Comment
from apps.projects.permissions import (
    ROLE_LABELS,
    Action,
    allowed_actions,
    can,
    effective_role,
    require,
)
from apps.projects.selectors import comment_counts, composition_activity
from apps.projects.views import activity_panel, sharing_panel

from . import diff, services
from .forms import (
    AttachmentForm,
    CompositionFilterForm,
    CompositionForm,
    CreditForm,
    NewSectionForm,
    SectionForm,
    VersionForm,
)
from .models import Composition, CompositionVersion
from .selectors import (
    attachments_by_category,
    current_file_versions,
    storage_used,
    visible_versions,
)
from .selectors import composition_list as filtered_compositions
from .snapshots import build_snapshot
from .tabs import tabs_for

logger = logging.getLogger(__name__)


def _composition(request, pk, action=Action.VIEW) -> Composition:
    composition = get_object_or_404(
        Composition.objects.visible_to(request.user).select_related("genre", "project"), pk=pk
    )
    require(request.user, action, composition)
    return composition


# --- Lista e formulário ----------------------------------------------------------------


@require_GET
@login_required
def composition_list(request):
    filter_form = CompositionFilterForm(request.GET, user=request.user)
    compositions = filtered_compositions(request.user, **filter_form.filters())
    return render(
        request,
        "compositions/list.html",
        {"page_obj": paginate(request, compositions), "filter_form": filter_form},
    )


@login_required
def composition_create(request):
    form = CompositionForm(**post_data(request), user=request.user)
    if request.method == "POST" and form.is_valid():
        composition = services.create_composition(by=request.user, **form.service_data())
        messages.success(request, _("Composição criada."))
        return redirect(composition)
    return render(request, "compositions/form.html", {"form": form, "is_new": True})


@login_required
def composition_edit(request, pk):
    composition = _composition(request, pk, Action.EDIT)
    form = CompositionForm(**post_data(request), instance=composition, user=request.user)
    if request.method == "POST" and form.is_valid():
        services.update_composition(composition, by=request.user, **form.service_data())
        messages.success(request, _("Composição atualizada."))
        return redirect(composition)
    return render(
        request, "compositions/form.html", {"form": form, "pk": composition.pk, "is_new": False}
    )


@require_POST
@login_required
def composition_trash(request, pk):
    composition = _composition(request, pk, Action.TRASH)
    services.trash_composition(composition, by=request.user)
    messages.success(
        request,
        _("“%(title)s” foi para a lixeira. Você pode restaurá-la em até 30 dias.")
        % {"title": composition.title},
    )
    return redirect("compositions:list")


# --- Detalhe e abas --------------------------------------------------------------------


@require_GET
@login_required
@vary_on_headers("HX-Request")
def composition_detail(request, pk, tab_slug=None):
    """
    Detalhe com a aba escolhida (a primeira, se nenhuma for pedida).

    Cada aba tem URL própria: o HTMX troca só o miolo e atualiza o endereço, e recarregar
    a página ou abrir o link direto mostra a mesma aba. O `Vary` impede que o navegador
    guarde o fragmento e o mostre como página inteira ao voltar.
    """
    composition = _composition(request, pk)
    tabs = tabs_for(request.user, composition)
    active = next((tab for tab in tabs if tab.slug == tab_slug), None)
    if active is None:
        if tab_slug is not None:
            raise Http404
        active = tabs[0]
    actions = allowed_actions(request.user, composition)
    project = composition.project
    context = {
        "composition": composition,
        "role_label": ROLE_LABELS[effective_role(request.user, composition)],
        # Quem só tem acesso à composição não precisa saber em que projeto ela está.
        "visible_project": project if project and can(request.user, Action.VIEW, project) else None,
        "tabs": tabs,
        "active_tab": active,
        "can_edit": Action.EDIT in actions,
        "can_trash": Action.TRASH in actions,
        "can_change_stage": Action.CHANGE_STAGE in actions,
        **active.context(request, composition),
    }
    # Ao voltar no histórico sem cópia local, o HTMX pede a página inteira.
    partial = request.htmx and not request.htmx.history_restore_request
    template = "compositions/partials/tabs.html" if partial else "compositions/detail.html"
    return render(request, template, context)


# --- Créditos (aba Resumo) -------------------------------------------------------------


def _credits_context(request, composition, form=None) -> dict:
    return {
        "composition": composition,
        "credits": composition.credits.select_related("participant"),
        "credit_form": form or CreditForm(user=request.user),
        "can_edit": can(request.user, Action.EDIT, composition),
    }


def summary_context(request, composition) -> dict:
    return {
        **_credits_context(request, composition),
        "artists": composition.artist_profiles.all(),
        "participant_form": ParticipantForm(),
    }


def _render_credits(request, composition, form=None):
    context = _credits_context(request, composition, form)
    return render(request, "compositions/partials/credits.html", context)


@require_POST
@login_required
def credit_add(request, pk):
    composition = _composition(request, pk, Action.EDIT)
    form = CreditForm(request.POST, user=request.user)
    if not form.is_valid():
        return _render_credits(request, composition, form)
    try:
        services.add_credit(composition, by=request.user, **form.cleaned_data)
    except services.CompositionError as exc:
        form.add_error(None, str(exc))
        return _render_credits(request, composition, form)
    return _render_credits(request, composition)


@require_POST
@login_required
def credit_remove(request, pk, credit_pk):
    composition = _composition(request, pk, Action.EDIT)
    services.remove_credit(get_object_or_404(composition.credits, pk=credit_pk), by=request.user)
    return _render_credits(request, composition)


# --- Compartilhamento ------------------------------------------------------------------


def sharing_tab_context(request, composition) -> dict:
    return {"composition": composition, **sharing_panel(request, composition)}


# --- Comentários e atividade -----------------------------------------------------------


def comments_context(request, composition) -> dict:
    return comments_panel(request.user, composition, Comment.TargetType.COMPOSITION, composition.pk)


def activity_context(request, composition) -> dict:
    return activity_panel(request, composition_activity(request.user, composition))


# --- Letra -----------------------------------------------------------------------------


def lyrics_context(request, composition) -> dict:
    return {
        "composition": composition,
        "sections": composition.lyric_sections.all(),
        "new_section_form": NewSectionForm(),
        "can_edit": can(request.user, Action.EDIT, composition),
    }


def _render_section(request, composition, section):
    return render(
        request,
        "compositions/partials/section_card.html",
        {"composition": composition, "section": section, "can_edit": True},
    )


def _render_section_form(request, composition, section, form):
    return render(
        request,
        "compositions/partials/section_form.html",
        {"composition": composition, "section": section, "form": form},
    )


def _section(request, pk, section_pk):
    composition = _composition(request, pk, Action.EDIT)
    return composition, get_object_or_404(composition.lyric_sections, pk=section_pk)


@require_GET
@login_required
def lyrics_full(request, pk):
    """Letra completa, somente leitura, com os rótulos de cada seção."""
    composition = _composition(request, pk)
    return render(
        request, "compositions/partials/lyrics_full.html", lyrics_context(request, composition)
    )


@require_GET
@login_required
def lyrics_editor(request, pk):
    composition = _composition(request, pk, Action.EDIT)
    return render(
        request, "compositions/partials/lyrics_editor.html", lyrics_context(request, composition)
    )


@require_POST
@login_required
def section_add(request, pk):
    """Cria a seção e já devolve o cartão em modo de edição, pronto para digitar."""
    composition = _composition(request, pk, Action.EDIT)
    form = NewSectionForm(request.POST)
    if not form.is_valid():
        # A tela só oferece tipos válidos e limita o rótulo: isto é um pedido adulterado.
        return HttpResponseBadRequest(_("Tipo ou rótulo de seção inválido."))
    section = services.add_section(composition, by=request.user, **form.cleaned_data)
    return _render_section_form(request, composition, section, SectionForm(instance=section))


@login_required
def section_detail(request, pk, section_pk):
    """GET devolve o cartão (cancelar a edição); POST salva só esta seção."""
    composition, section = _section(request, pk, section_pk)
    if request.method == "POST":
        form = SectionForm(request.POST, instance=section)
        if not form.is_valid():
            return _render_section_form(request, composition, section, form)
        services.update_section(section, by=request.user, **form.cleaned_data)
    return _render_section(request, composition, section)


@require_GET
@login_required
def section_edit(request, pk, section_pk):
    composition, section = _section(request, pk, section_pk)
    return _render_section_form(request, composition, section, SectionForm(instance=section))


@require_POST
@login_required
def section_remove(request, pk, section_pk):
    _parent, section = _section(request, pk, section_pk)
    services.remove_section(section, by=request.user)
    # Corpo vazio com 200: o HTMX troca o cartão por nada (com 204 ele não trocaria).
    return HttpResponse("")


@require_POST
@login_required
def section_duplicate(request, pk, section_pk):
    composition, section = _section(request, pk, section_pk)
    copy = services.duplicate_section(section, by=request.user)
    return _render_section(request, composition, copy)


@require_POST
@login_required
def section_order(request, pk):
    """Recebe `order` repetido (order=3&order=1...), na ordem em que os cartões ficaram."""
    composition = _composition(request, pk, Action.EDIT)
    try:
        ordered_ids = [int(value) for value in request.POST.getlist("order")]
        services.reorder_sections(composition, ordered_ids, by=request.user)
    except ValueError:
        return HttpResponseBadRequest(_("Ordem inválida."))
    except services.CompositionError as exc:
        return HttpResponseBadRequest(str(exc))
    return HttpResponse(status=204)


# --- Arquivos --------------------------------------------------------------------------


def files_context(request, composition, *, form=None, version_form=None) -> dict:
    """`version_form` é o formulário de nova versão que voltou com erro, se houver."""
    groups = attachments_by_category(composition)
    can_manage = can(request.user, Action.MANAGE_FILES, composition)
    everything = [attachment for _label, attachments in groups for attachment in attachments]
    counts = comment_counts(Comment.TargetType.ATTACHMENT, [item.pk for item in everything])
    for attachment in everything:
        attachment.comment_count = counts.get(attachment.pk, 0)
    if can_manage:
        for attachment in everything:
            failed = version_form and version_form.attachment.pk == attachment.pk
            attachment.version_form = version_form if failed else VersionForm(attachment=attachment)
    return {
        "composition": composition,
        "groups": groups,
        "storage_used": storage_used(composition),
        "attachment_form": form or AttachmentForm(),
        "can_manage_files": can_manage,
        "max_upload_bytes": settings.MAX_UPLOAD_BYTES,
    }


def _render_files(request, composition, **forms):
    context = files_context(request, composition, **forms)
    return render(request, "compositions/partials/tab_files.html", context)


def _attachment(request, pk, attachment_pk):
    composition = _composition(request, pk, Action.MANAGE_FILES)
    return composition, get_object_or_404(composition.attachments, pk=attachment_pk)


@require_POST
@login_required
def attachment_add(request, pk):
    composition = _composition(request, pk, Action.MANAGE_FILES)
    form = AttachmentForm(request.POST, request.FILES)
    if not form.is_valid():
        return _render_files(request, composition, form=form)
    services.upload_new_attachment(composition, by=request.user, **form.cleaned_data)
    return _render_files(request, composition)


@require_POST
@login_required
def version_add(request, pk, attachment_pk):
    composition, attachment = _attachment(request, pk, attachment_pk)
    form = VersionForm(request.POST, request.FILES, attachment=attachment)
    if not form.is_valid():
        return _render_files(request, composition, version_form=form)
    services.upload_new_version(attachment, by=request.user, **form.cleaned_data)
    return _render_files(request, composition)


@require_POST
@login_required
def attachment_trash(request, pk, attachment_pk):
    composition, attachment = _attachment(request, pk, attachment_pk)
    services.trash_attachment(attachment, by=request.user)
    return _render_files(request, composition)


@require_safe
@login_required
def attachment_file(request, pk):
    """
    Entrega uma versão de arquivo a quem pode ver a composição; para os demais, 404.

    `?download=1` força o download. ZIP é sempre baixado, porque o navegador não o mostra.
    """
    version = get_object_or_404(visible_versions(request.user), pk=pk)
    require(request.user, Action.VIEW, version.attachment.composition)
    try:
        response = ranged_file_response(request, version.file.path, version.mime)
    except FileNotFoundError as exc:
        logger.error("Arquivo da versão %s não está no disco.", version.pk)
        raise Http404 from exc
    download = "download" in request.GET or not version.opens_in_browser
    # A função do Django escapa o nome original, que pode ter aspas e acentos.
    response["Content-Disposition"] = content_disposition_header(download, version.original_name)
    # Impede o navegador de "adivinhar" outro tipo e executar o conteúdo.
    response["X-Content-Type-Options"] = "nosniff"
    # Sem cópia reaproveitada sem consulta: perder o acesso vale já no próximo pedido.
    response["Cache-Control"] = "private, no-cache"
    return response


# --- Versões ---------------------------------------------------------------------------

# Valor de `?a=`/`?b=` que representa a composição como está agora.
CURRENT = "atual"


def versions_context(request, composition) -> dict:
    page_obj = paginate(request, composition.versions.select_related("author__profile"))
    # O resumo de cada versão precisa da anterior, inclusive da última da página seguinte.
    numbers = [version.number for version in page_obj]
    snapshots = dict(
        composition.versions.filter(number__in={number - 1 for number in numbers}).values_list(
            "number", "snapshot"
        )
    )
    for version in page_obj:
        previous = snapshots.get(version.number - 1)
        version.changes = diff.changed_parts(previous, version.snapshot) if previous else None
    return {
        "composition": composition,
        "page_obj": page_obj,
        "note_min_length": services.NOTE_MIN_LENGTH,
        "can_version": can(request.user, Action.CREATE_VERSION, composition),
    }


@require_POST
@login_required
def version_create(request, pk):
    composition = _composition(request, pk, Action.CREATE_VERSION)
    note = request.POST.get("note", "")
    if len(note) > CompositionVersion._meta.get_field("note").max_length:
        messages.error(request, _("A nota é longa demais (máximo de 255 caracteres)."))
        return redirect("compositions:tab", pk=pk, tab_slug="versoes")
    try:
        version = services.create_version(composition, author=request.user, note=note)
    except services.CompositionError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Versão %(number)s salva.") % {"number": version.number})
    return redirect("compositions:tab", pk=pk, tab_slug="versoes")


@require_GET
@login_required
def version_detail(request, pk, number):
    composition = _composition(request, pk)
    version = get_object_or_404(
        composition.versions.select_related("author__profile"), number=number
    )
    snapshot = version.snapshot
    available = current_file_versions(composition, snapshot)
    attachments = [
        {**item, "file": available.get((item["attachment_id"], item["version_number"]))}
        for item in diff.attachment_rows(snapshot)
    ]
    return render(
        request,
        "compositions/version_detail.html",
        {
            "composition": composition,
            "version": version,
            "metadata": diff.metadata_rows(snapshot),
            "credits": diff.credit_names(snapshot),
            "sections": [
                {"heading": diff.section_heading(section), "text": section["text"]}
                for section in snapshot["sections"]
            ],
            "attachments": attachments,
            "can_version": can(request.user, Action.CREATE_VERSION, composition),
        },
    )


def _snapshot_for(composition, choice: str) -> dict:
    """Snapshot da versão escolhida na comparação; valor desconhecido → 404."""
    if choice == CURRENT:
        return build_snapshot(composition)
    # O limite de tamanho evita converter um número absurdo vindo da URL.
    if not (choice.isascii() and choice.isdigit() and len(choice) <= 9):
        raise Http404
    return get_object_or_404(composition.versions, number=int(choice)).snapshot


@require_GET
@login_required
def version_compare(request, pk):
    """Compara `?a=` (antes) com `?b=` (depois); padrão: última versão × estado atual."""
    composition = _composition(request, pk)
    versions = list(composition.versions.only("number", "note"))
    if not versions:
        messages.info(request, _("Salve uma versão para poder comparar."))
        return redirect("compositions:tab", pk=pk, tab_slug="versoes")
    before = request.GET.get("a") or str(versions[0].number)
    after = request.GET.get("b") or CURRENT
    choices = [
        (CURRENT, _("Estado atual")),
        *(
            (
                str(version.number),
                _("Versão %(number)s: %(note)s")
                % {"number": version.number, "note": Truncator(version.note).chars(50)},
            )
            for version in versions
        ),
    ]
    return render(
        request,
        "compositions/version_compare.html",
        {
            "composition": composition,
            "choices": choices,
            "before": before,
            "after": after,
            "comparison": diff.compare(
                _snapshot_for(composition, before), _snapshot_for(composition, after)
            ),
        },
    )


@require_POST
@login_required
def version_restore(request, pk, number):
    composition = _composition(request, pk, Action.CREATE_VERSION)
    version = get_object_or_404(composition.versions, number=number)
    try:
        result = services.restore_version(version, actor=request.user)
    except services.CompositionError as exc:
        messages.error(request, str(exc))
        return redirect("compositions:version_detail", pk=pk, number=number)
    messages.success(
        request,
        _("Versão %(old)s restaurada. O resultado foi salvo como versão %(new)s.")
        % {"old": number, "new": result.version.number},
    )
    if result.warnings:
        messages.warning(
            request,
            _("Não foi possível recuperar, porque não existe mais: %(items)s.")
            % {"items": ", ".join(result.warnings)},
        )
    return redirect("compositions:tab", pk=pk, tab_slug="versoes")
