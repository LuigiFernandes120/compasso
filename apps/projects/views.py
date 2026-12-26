"""
Telas de projetos, compartilhamento, convites e área do empresário.

O compartilhamento é igual para composições e projetos: as mesmas views atendem os dois,
e o tipo do alvo vem na URL (`/compartilhar/composicao/1/...`).
"""

from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.compositions.models import Composition
from apps.core.forms import post_data
from apps.core.pagination import paginate

from . import services
from .forms import ActivityFilterForm, AddCompositionForm, InviteForm, ProjectForm
from .models import Invitation, Membership, Project
from .permissions import (
    ROLE_LABELS,
    Action,
    Role,
    allowed_actions,
    can,
    effective_role,
    manageable_roles,
    require,
)
from .selectors import (
    managed_links,
    project_activity,
    project_list,
    sharing_context,
    with_local_day,
)

# --- Projetos --------------------------------------------------------------------------


def _project(request, pk, action=Action.VIEW) -> Project:
    project = get_object_or_404(Project.objects.visible_to(request.user), pk=pk)
    require(request.user, action, project)
    return project


@require_GET
@login_required
def list_view(request):
    term = request.GET.get("q", "").strip()
    page_obj = paginate(request, project_list(request.user, term))
    return render(request, "projects/list.html", {"page_obj": page_obj, "q": term})


@login_required
def create(request):
    form = ProjectForm(**post_data(request))
    if request.method == "POST" and form.is_valid():
        project = services.create_project(by=request.user, **form.cleaned_data)
        messages.success(request, _("Projeto criado."))
        return redirect(project)
    return render(request, "projects/form.html", {"form": form})


@require_GET
@login_required
def detail(request, pk):
    project = _project(request, pk)
    actions = allowed_actions(request.user, project)
    can_edit = Action.EDIT in actions
    # Quem está no projeto vê todas as composições dele: o papel é herdado.
    compositions = project.compositions.select_related("genre")
    return render(
        request,
        "projects/detail.html",
        {
            "project": project,
            "page_obj": paginate(request, compositions),
            "role_label": ROLE_LABELS[effective_role(request.user, project)],
            "can_edit": can_edit,
            "can_trash": Action.TRASH in actions,
            "can_view_finance": Action.VIEW_FINANCE in actions,
            "add_form": AddCompositionForm(user=request.user) if can_edit else None,
            **sharing_panel(request, project),
        },
    )


@login_required
def edit(request, pk):
    project = _project(request, pk, Action.EDIT)
    form = ProjectForm(**post_data(request), instance=project)
    if request.method == "POST" and form.is_valid():
        data = dict(form.cleaned_data)
        if "cover" not in form.changed_data:
            data["cover"] = None  # mantém a capa atual
        project = services.update_project(project, by=request.user, **data)
        messages.success(request, _("Projeto atualizado."))
        return redirect(project)
    return render(request, "projects/form.html", {"form": form, "project": project})


@require_POST
@login_required
def trash(request, pk):
    project = _project(request, pk, Action.TRASH)
    services.trash_project(project, by=request.user)
    messages.success(
        request,
        _("“%(name)s” foi para a lixeira. As composições dele continuam disponíveis.")
        % {"name": project.name},
    )
    return redirect("projects:list")


@require_POST
@login_required
def composition_add(request, pk):
    project = _project(request, pk, Action.EDIT)
    form = AddCompositionForm(request.POST, user=request.user)
    if not form.is_valid():
        messages.error(request, _("Escolha uma composição sua que não esteja em outro projeto."))
        return redirect(project)
    composition = form.cleaned_data["composition"]
    try:
        services.add_composition(project, composition, by=request.user)
    except services.CollaborationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request, _("“%(title)s” entrou no projeto.") % {"title": composition.title}
        )
    return redirect(project)


@require_POST
@login_required
def composition_remove(request, pk):
    """Usada na tela do projeto e na da composição; volta para a que a pessoa ainda vê."""
    composition = get_object_or_404(Composition.objects.visible_to(request.user), pk=pk)
    project = composition.project
    services.remove_composition(composition, by=request.user)
    messages.success(request, _("“%(title)s” saiu do projeto.") % {"title": composition.title})
    if project and can(request.user, Action.VIEW, project):
        return redirect(project)
    return redirect(composition)


# --- Atividade -------------------------------------------------------------------------


def activity_panel(request, events) -> dict:
    """Contexto de `projects/partials/activity_feed.html`, para eventos já autorizados."""
    form = ActivityFilterForm(request.GET, events=events)
    page_obj = paginate(request, form.filtered().select_related("actor__profile", "composition"))
    today = timezone.localdate()
    return {
        "activity_form": form,
        "page_obj": page_obj,
        "events": with_local_day(page_obj),
        "today": today,
        "yesterday": today - timedelta(days=1),
        "is_filtered": any(form.cleaned_data.values()),
    }


@require_GET
@login_required
def activity(request, pk):
    """Eventos do projeto e das composições dele que a pessoa vê."""
    project = _project(request, pk)
    context = activity_panel(request, project_activity(request.user, project))
    return render(
        request, "projects/activity.html", {"project": project, "show_composition": True, **context}
    )


# --- Compartilhamento ------------------------------------------------------------------

TARGET_MODELS = {"composicao": Composition, "projeto": Project}


def sharing_panel(request, target) -> dict:
    """Contexto do painel "Compartilhamento" (tela do projeto e aba da composição)."""
    context = sharing_context(request.user, target)
    roles = context["manageable_roles"]
    return {
        **context,
        "role_choices": [(role.value, ROLE_LABELS[role]) for role in roles],
        "invite_form": InviteForm(roles=roles, initial={"role": Role.VIEWER}) if roles else None,
    }


def _target(request, kind, pk, action=Action.VIEW):
    model = TARGET_MODELS.get(kind)
    if model is None:
        raise Http404
    target = get_object_or_404(model.objects.visible_to(request.user), pk=pk)
    require(request.user, action, target)
    return target


def _back(user, target):
    """Volta ao painel, ou à lista se a pessoa acabou de perder o acesso."""
    is_project = isinstance(target, Project)
    if not can(user, Action.VIEW, target):
        return redirect("projects:list" if is_project else "compositions:list")
    if is_project:
        return redirect(target)
    return redirect("compositions:tab", pk=target.pk, tab_slug="compartilhamento")


def _run(request, target, operation, success: str):
    """Executa um serviço e transforma o resultado em mensagem e redirecionamento."""
    try:
        operation()
    except services.CollaborationError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, success)
    return _back(request.user, target)


@require_POST
@login_required
def invite(request, kind, pk):
    target = _target(request, kind, pk, Action.MANAGE_MEMBERS)
    form = InviteForm(request.POST, roles=manageable_roles(request.user, target))
    if not form.is_valid():
        messages.error(request, _("Informe um e-mail válido e um papel que você possa conceder."))
        return _back(request.user, target)

    def send():
        invitation = services.invite(target, by=request.user, **form.cleaned_data)
        services.send_invitation_email(request, invitation)

    success = _("Convite enviado para %(email)s.") % {"email": form.cleaned_data["email"]}
    return _run(request, target, send, success)


def _member(request, kind, pk, member_pk):
    target = _target(request, kind, pk, Action.MANAGE_MEMBERS)
    # Só membros diretos deste alvo: os herdados pertencem ao projeto e são alterados lá.
    return target, get_object_or_404(target.memberships, pk=member_pk)


@require_POST
@login_required
def member_role(request, kind, pk, member_pk):
    target, member = _member(request, kind, pk, member_pk)
    role = request.POST.get("role", "")
    if role not in list(Role):
        messages.error(request, _("Papel inválido."))
        return _back(request.user, target)
    return _run(
        request,
        target,
        lambda: services.change_role(member, role=role, by=request.user),
        _("Papel atualizado."),
    )


@require_POST
@login_required
def member_remove(request, kind, pk, member_pk):
    target, member = _member(request, kind, pk, member_pk)
    return _run(
        request,
        target,
        lambda: services.remove_member(member, by=request.user),
        _("Acesso removido."),
    )


@require_POST
@login_required
def leave(request, kind, pk):
    target = _target(request, kind, pk)
    return _run(request, target, lambda: services.leave(target, user=request.user), _("Você saiu."))


@require_POST
@login_required
def transfer(request, kind, pk):
    target = _target(request, kind, pk, Action.TRANSFER)
    member_pk = request.POST.get("member", "")
    if not (member_pk.isascii() and member_pk.isdigit() and len(member_pk) < 19):
        raise Http404
    member = get_object_or_404(Membership, pk=member_pk, pk__in=target.memberships.values("pk"))
    return _run(
        request,
        target,
        lambda: services.transfer_ownership(target, to=member.user, by=request.user),
        _("Propriedade transferida para %(name)s.") % {"name": member.user.get_full_name()},
    )


def _invitation_of(request, kind, pk, invitation_pk):
    target = _target(request, kind, pk, Action.MANAGE_MEMBERS)
    return target, get_object_or_404(target.invitations, pk=invitation_pk)


@require_POST
@login_required
def invitation_cancel(request, kind, pk, invitation_pk):
    target, invitation = _invitation_of(request, kind, pk, invitation_pk)
    return _run(
        request,
        target,
        lambda: services.cancel_invitation(invitation, by=request.user),
        _("Convite cancelado."),
    )


@require_POST
@login_required
def invitation_resend(request, kind, pk, invitation_pk):
    target, invitation = _invitation_of(request, kind, pk, invitation_pk)

    def resend():
        fresh = services.resend_invitation(invitation, by=request.user)
        services.send_invitation_email(request, fresh)

    return _run(request, target, resend, _("Convite reenviado; vale por mais 7 dias."))


# --- Convite recebido ------------------------------------------------------------------


@require_GET
@never_cache
def invitation(request, token):
    """
    Página do link do e-mail; não exige login.

    Quem não tem conta vai ao cadastro com o e-mail do convite, e volta para cá.
    """
    services.expire_invitations()
    invitation = get_object_or_404(
        Invitation.objects.select_related("composition", "project", "invited_by"), token=token
    )
    return render(
        request,
        "projects/invitation.html",
        {
            "invitation": invitation,
            "target": invitation.target,
            "is_available": invitation.is_open and not invitation.target.is_deleted,
            "is_invited": invitation.is_for(request.user),
        },
    )


@require_POST
@login_required
def invitation_accept(request, token):
    invitation = get_object_or_404(Invitation, token=token)
    try:
        services.accept_invitation(invitation, user=request.user)
    except services.CollaborationError as exc:
        messages.error(request, str(exc))
        return redirect(invitation)
    messages.success(
        request, _("Agora você colabora em “%(title)s”.") % {"title": invitation.target}
    )
    destination = invitation.target.get_absolute_url()
    if not request.user.onboarding_completed:
        # O assistente de primeiro acesso vem antes; ao terminar, ele leva para cá.
        request.session["after_onboarding"] = destination
    return redirect(destination)


@require_POST
@login_required
def invitation_decline(request, token):
    invitation = get_object_or_404(Invitation, token=token)
    try:
        services.decline_invitation(invitation, user=request.user)
    except services.CollaborationError as exc:
        messages.error(request, str(exc))
    return redirect(invitation)


# --- Área do empresário ----------------------------------------------------------------


@require_GET
@login_required
def managed(request):
    return render(request, "projects/managed.html", {"links": managed_links(request.user)})


@require_GET
@login_required
def managed_artist(request, artist_pk):
    """Composições de um artista gerenciado; sem a flag, a página não existe (404)."""
    link = get_object_or_404(
        managed_links(request.user), artist_profile_id=artist_pk, can_view_compositions=True
    )
    compositions = (
        Composition.objects.visible_to(request.user)
        .filter(artist_profiles=artist_pk)
        .select_related("genre")
    )
    return render(
        request,
        "projects/managed_artist.html",
        {"artist": link.artist_profile, "page_obj": paginate(request, compositions)},
    )
