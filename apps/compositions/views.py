"""
Telas de composições: lista, formulário, detalhe com abas, letra e créditos.

Todo acesso passa por `_composition`, que aplica `visible_to` (404 para quem não vê) e
`require` (403 para quem vê mas não pode agir). As seções e os créditos são sempre
buscados **dentro** da composição já autorizada, nunca só pelo id da URL.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.vary import vary_on_headers

from apps.core.forms import post_data
from apps.core.pagination import paginate
from apps.profiles.forms import ParticipantForm
from apps.projects.permissions import Action, can, require

from . import services
from .forms import (
    CompositionFilterForm,
    CompositionForm,
    CreditForm,
    NewSectionForm,
    SectionForm,
)
from .models import Composition
from .selectors import composition_list as filtered_compositions
from .tabs import tabs_for


def _composition(request, pk, action=Action.VIEW) -> Composition:
    composition = get_object_or_404(
        Composition.objects.visible_to(request.user).select_related("genre"), pk=pk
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
        services.update_composition(composition, **form.service_data())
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
    context = {
        "composition": composition,
        "tabs": tabs,
        "active_tab": active,
        "can_edit": can(request.user, Action.EDIT, composition),
        "can_trash": can(request.user, Action.TRASH, composition),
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
        services.add_credit(composition, **form.cleaned_data)
    except services.CompositionError as exc:
        form.add_error(None, str(exc))
        return _render_credits(request, composition, form)
    return _render_credits(request, composition)


@require_POST
@login_required
def credit_remove(request, pk, credit_pk):
    composition = _composition(request, pk, Action.EDIT)
    services.remove_credit(get_object_or_404(composition.credits, pk=credit_pk))
    return _render_credits(request, composition)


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
    section = services.add_section(composition, **form.cleaned_data)
    return _render_section_form(request, composition, section, SectionForm(instance=section))


@login_required
def section_detail(request, pk, section_pk):
    """GET devolve o cartão (cancelar a edição); POST salva só esta seção."""
    composition, section = _section(request, pk, section_pk)
    if request.method == "POST":
        form = SectionForm(request.POST, instance=section)
        if not form.is_valid():
            return _render_section_form(request, composition, section, form)
        services.update_section(section, **form.cleaned_data)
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
    services.remove_section(section)
    # Corpo vazio com 200: o HTMX troca o cartão por nada (com 204 ele não trocaria).
    return HttpResponse("")


@require_POST
@login_required
def section_duplicate(request, pk, section_pk):
    composition, section = _section(request, pk, section_pk)
    return _render_section(request, composition, services.duplicate_section(section))


@require_POST
@login_required
def section_order(request, pk):
    """Recebe `order` repetido (order=3&order=1...), na ordem em que os cartões ficaram."""
    composition = _composition(request, pk, Action.EDIT)
    try:
        ordered_ids = [int(value) for value in request.POST.getlist("order")]
        services.reorder_sections(composition, ordered_ids)
    except ValueError:
        return HttpResponseBadRequest(_("Ordem inválida."))
    except services.CompositionError as exc:
        return HttpResponseBadRequest(str(exc))
    return HttpResponse(status=204)
