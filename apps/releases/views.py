"""
Telas de lançamentos: lista, formulário, detalhe com tracklist, links e status.

Todo acesso passa por `_release`: 404 para quem não vê e 403 para quem só lê.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_GET, require_POST

from apps.core.forms import post_data
from apps.core.pagination import paginate
from apps.profiles.forms import LinksForm
from apps.profiles.permissions import artist_profiles_for, get_membership_or_404
from apps.profiles.selectors import platform_urls
from apps.projects.permissions import allowed_actions, require

from . import services
from .forms import ReleaseFilterForm, ReleaseForm
from .models import Release
from .permissions import ReleaseAction
from .selectors import addable_tracks, release_list, tracklist


def _release(request, pk, action=ReleaseAction.VIEW) -> Release:
    release = get_object_or_404(
        Release.objects.visible_to(request.user).select_related("artist_profile"), pk=pk
    )
    require(request.user, action, release)
    return release


# --- Lista e formulário ----------------------------------------------------------------


@require_GET
@login_required
def list_view(request):
    filter_form = ReleaseFilterForm(request.GET, user=request.user)
    releases = release_list(request.user, **filter_form.filters())
    return render(
        request,
        "releases/list.html",
        {"page_obj": paginate(request, releases), "filter_form": filter_form},
    )


@require_GET
@login_required
def artist_releases(request, pk):
    """Aba "Lançamentos" do perfil artístico."""
    membership = get_membership_or_404(request.user, pk)
    artist = membership.artist_profile
    return render(
        request,
        "releases/artist.html",
        {
            "artist": artist,
            "is_owner": membership.is_owner,
            "page_obj": paginate(request, release_list(request.user, artist=artist)),
        },
    )


@login_required
def create(request):
    if not artist_profiles_for(request.user).exists():
        messages.info(request, _("Crie um perfil artístico antes de cadastrar um lançamento."))
        return redirect("profiles:artist_create")
    # `?artist=` vem da aba do perfil; um valor inválido só deixa de pré-selecionar.
    form = ReleaseForm(
        **post_data(request),
        user=request.user,
        initial={"artist_profile": request.GET.get("artist")},
    )
    if request.method == "POST" and form.is_valid():
        release = services.create_release(by=request.user, **form.cleaned_data)
        messages.success(request, _("Lançamento criado. Agora monte a tracklist."))
        return redirect(release)
    return render(request, "releases/form.html", {"form": form})


@login_required
def edit(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    form = ReleaseForm(**post_data(request), instance=release, user=request.user)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        if "cover" not in form.changed_data:
            data["cover"] = None  # mantém a capa atual
        try:
            release = services.update_release(release, by=request.user, **data)
        except services.ReleaseError as exc:
            # Dos campos do formulário, só a data pode contrariar o status atual.
            form.add_error("release_date", str(exc))
        else:
            messages.success(request, _("Lançamento atualizado."))
            return redirect(release)
    return render(request, "releases/form.html", {"form": form, "release": release})


@require_POST
@login_required
def trash(request, pk):
    release = _release(request, pk, ReleaseAction.DELETE)
    services.trash_release(release, by=request.user)
    messages.success(
        request,
        _("“%(title)s” foi para a lixeira. Você pode restaurá-lo em até 30 dias.")
        % {"title": release.title},
    )
    return redirect("releases:list")


# --- Detalhe ---------------------------------------------------------------------------


@require_GET
@login_required
def detail(request, pk):
    release = _release(request, pk)
    actions = allowed_actions(request.user, release)
    return render(
        request,
        "releases/detail.html",
        {
            "release": release,
            "tracks": tracklist(request.user, release),
            "links": [(platform, url) for platform, url in platform_urls(release) if url],
            "featured": release.featured_artists.all(),
            "can_edit": ReleaseAction.EDIT in actions,
            "can_revert": ReleaseAction.REVERT in actions,
            "can_delete": ReleaseAction.DELETE in actions,
            "can_view_finance": ReleaseAction.VIEW_FINANCE in actions,
        },
    )


@require_POST
@login_required
def status_change(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    try:
        result = services.set_status(release, request.POST.get("status", ""), by=request.user)
    except services.ReleaseError as exc:
        messages.error(request, str(exc))
        return redirect(release)
    text = _("Status do lançamento: %(status)s.") % {
        "status": result.release.get_status_display().lower()
    }
    if count := len(result.advanced):
        text += " " + ngettext(
            "%(count)s música foi para a etapa “Lançada”.",
            "%(count)s músicas foram para a etapa “Lançada”.",
            count,
        ) % {"count": count}
    messages.success(request, text)
    if result.skipped:
        messages.warning(
            request,
            _("A etapa não mudou por falta de permissão em: %(titles)s.")
            % {"titles": ", ".join(composition.title for composition in result.skipped)},
        )
    return redirect(release)


@login_required
def links(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    form = LinksForm(**post_data(request), target=release)
    if request.method == "POST" and form.is_valid():
        services.set_links(release, form.links(), by=request.user)
        messages.success(request, _("Links atualizados."))
        return redirect(release)
    return render(request, "releases/links.html", {"form": form, "release": release})


# --- Tracklist (HTMX) ------------------------------------------------------------------


def _change_tracks(request, release, change):
    """
    Aplica `change` e devolve o painel com a lista que ficou no banco.

    Também em caso de recusa: a tela se corrige sozinha e mostra o motivo.
    """
    error = ""
    try:
        change()
    except services.ReleaseError as exc:
        error = str(exc)
    return render(
        request,
        "releases/partials/tracklist.html",
        {
            "release": release,
            "tracks": tracklist(request.user, release),
            "can_edit": True,
            "track_error": error,
        },
    )


def _ids(request, name) -> list[int]:
    try:
        return [int(value) for value in request.POST.getlist(name)]
    except ValueError as exc:
        raise Http404 from exc


@require_GET
@login_required
def track_search(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    compositions = addable_tracks(request.user, release, request.GET.get("q", ""))
    return render(
        request,
        "releases/partials/track_results.html",
        {"release": release, "compositions": compositions},
    )


@require_POST
@login_required
def track_add(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    ids = _ids(request, "composition")
    if len(ids) != 1:
        raise Http404
    return _change_tracks(
        request, release, lambda: services.add_track(release, ids[0], by=request.user)
    )


@require_POST
@login_required
def track_remove(request, pk, composition_pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    return _change_tracks(
        request, release, lambda: services.remove_track(release, composition_pk, by=request.user)
    )


@require_POST
@login_required
def track_order(request, pk):
    release = _release(request, pk, ReleaseAction.EDIT)
    order = _ids(request, "order")
    return _change_tracks(
        request, release, lambda: services.reorder_tracks(release, order, by=request.user)
    )
