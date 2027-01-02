"""
Telas de perfil, perfis artísticos, vínculos com empresários e participantes.

Views finas: conferem acesso (`permissions.py`), validam o formulário e chamam
`services.py`. Toda ação que altera dados é POST (formulário com CSRF).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import UpdateView
from django_htmx.http import reswap, retarget, trigger_client_event

from apps.core.forms import post_data
from apps.core.images import delete_replaced_file
from apps.core.pagination import paginate
from apps.core.search import icontains_unaccent

from . import services
from .forms import (
    ArtistProfileForm,
    LinksForm,
    ManagerFlagsForm,
    ManagerInviteForm,
    MemberEmailForm,
    ParticipantForm,
    ProfileForm,
    PublicPageForm,
    TransferOwnershipForm,
)
from .models import ArtistMember, ManagerLink
from .permissions import (
    artist_profiles_for,
    get_membership_or_404,
    participants_for,
    require_artist_owner,
)
from .selectors import expense_links_of, public_page, public_releases

# --- Perfil do usuário -----------------------------------------------------------------


class ProfileEditView(LoginRequiredMixin, SuccessMessageMixin, UpdateView):
    form_class = ProfileForm
    template_name = "profiles/profile_form.html"
    success_url = reverse_lazy("profiles:profile")
    success_message = gettext_lazy("Perfil atualizado.")

    def get_object(self, queryset=None):
        profile = self.request.user.profile
        # Guardado antes da validação: depois dela a instância já tem o arquivo novo.
        self._old_avatar = profile.avatar.name
        return profile

    def form_valid(self, form):
        response = super().form_valid(form)
        delete_replaced_file(self._old_avatar, self.object.avatar)
        return response


# --- Perfis artísticos -----------------------------------------------------------------


@login_required
def artist_list(request):
    artists = (
        artist_profiles_for(request.user)
        .prefetch_related("genres")
        .annotate(member_count=Count("memberships", distinct=True))
        .order_by("stage_name")
    )
    owned_ids = set(
        ArtistMember.objects.filter(user=request.user, role=ArtistMember.Role.OWNER).values_list(
            "artist_profile_id", flat=True
        )
    )
    return render(
        request,
        "profiles/artist_list.html",
        {"artists": artists, "owned_ids": owned_ids},
    )


@login_required
def artist_create(request):
    form = ArtistProfileForm(**post_data(request))
    if request.method == "POST" and form.is_valid():
        try:
            artist = services.create_artist_profile(
                owner=request.user,
                stage_name=form.cleaned_data["stage_name"],
                bio=form.cleaned_data["bio"],
                genres=form.cleaned_data["genres"],
                photo=form.cleaned_data.get("photo") or None,
            )
        except services.ProfileError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, _("Perfil artístico criado."))
            return redirect("profiles:artist_detail", pk=artist.pk)
    return render(request, "profiles/artist_form.html", {"form": form, "is_new": True})


@login_required
def artist_detail(request, pk):
    membership = get_membership_or_404(request.user, pk)
    artist = membership.artist_profile
    members = artist.memberships.select_related("user__profile").order_by("-role", "created_at")
    context = {
        "artist": artist,
        "membership": membership,
        "members": members,
        "is_owner": membership.is_owner,
        "member_form": MemberEmailForm(),
        "transfer_form": TransferOwnershipForm(artist),
        "expense_links": expense_links_of(membership),
    }
    return render(request, "profiles/artist_detail.html", context)


@login_required
def artist_edit(request, pk):
    artist = require_artist_owner(request.user, pk)
    old_photo = artist.photo.name
    form = ArtistProfileForm(**post_data(request), instance=artist)
    if request.method == "POST" and form.is_valid():
        form.save()
        delete_replaced_file(old_photo, artist.photo)
        messages.success(request, _("Perfil artístico atualizado."))
        return redirect("profiles:artist_detail", pk=artist.pk)
    return render(
        request, "profiles/artist_form.html", {"form": form, "artist": artist, "is_new": False}
    )


@login_required
def artist_platform_links(request, pk):
    artist = require_artist_owner(request.user, pk)
    form = LinksForm(**post_data(request), target=artist)
    if request.method == "POST" and form.is_valid():
        services.set_artist_links(artist, form.links(), by=request.user)
        messages.success(request, _("Links atualizados."))
        return redirect("profiles:artist_public", pk=artist.pk)
    return render(request, "profiles/platform_links.html", {"form": form, "artist": artist})


@login_required
def artist_public(request, pk):
    """Configuração da página pública."""
    artist = require_artist_owner(request.user, pk)
    form = PublicPageForm(**post_data(request), instance=artist)
    if request.method == "POST" and form.is_valid():
        try:
            artist = services.update_public_page(artist, by=request.user, **form.cleaned_data)
        except services.ProfileError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(
                request,
                _("Página pública no ar.") if artist.is_public else _("Configuração salva."),
            )
            return redirect("profiles:artist_public", pk=artist.pk)
    # Relido: a validação já pôs na instância o que foi digitado, mesmo recusado.
    saved = require_artist_owner(request.user, pk)
    context = {
        "artist": saved,
        "is_owner": True,
        "form": form,
        "blocks": [form[name] for name in services.PUBLIC_BLOCKS],
        "public_url": request.build_absolute_uri(
            reverse("profiles:public_page", args=[saved.slug])
        ),
    }
    return render(request, "profiles/artist_public.html", context)


@require_GET
@login_required
def artist_preview(request, pk):
    """A página como o visitante a veria com a configuração salva, publicada ou não."""
    artist = require_artist_owner(request.user, pk)
    page = public_page(artist)
    # As rotas públicas das imagens dariam 404 num perfil privado: aqui valem as internas.
    covers = {release.pk: release.cover_url for release in public_releases(artist)}
    for release in page["releases"]:
        release["cover_url"] = covers[release["pk"]]
    context = {"page": page, "photo_url": artist.photo_url, "preview": True, "artist_pk": pk}
    return render(request, "profiles/public_page.html", context)


@require_POST
@login_required
def artist_trash(request, pk):
    artist = require_artist_owner(request.user, pk)
    services.trash_artist(artist, by=request.user)
    messages.success(
        request,
        _("“%(name)s” foi para a lixeira. Você pode restaurá-lo em até 30 dias.")
        % {"name": artist.stage_name},
    )
    return redirect("profiles:artist_list")


@require_POST
@login_required
def member_add(request, pk):
    artist = require_artist_owner(request.user, pk)
    form = MemberEmailForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Informe um e-mail válido."))
    else:
        try:
            member = services.add_member(artist, email=form.cleaned_data["email"], by=request.user)
        except services.ProfileError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(
                request, _("%(name)s agora é membro.") % {"name": member.user.get_full_name()}
            )
    return redirect("profiles:artist_detail", pk=artist.pk)


@require_POST
@login_required
def member_remove(request, pk, member_pk):
    artist = require_artist_owner(request.user, pk)
    member = get_object_or_404(ArtistMember, pk=member_pk, artist_profile=artist)
    try:
        services.remove_member(artist, member, by=request.user)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Membro removido."))
    return redirect("profiles:artist_detail", pk=artist.pk)


@require_POST
@login_required
def artist_leave(request, pk):
    membership = get_membership_or_404(request.user, pk)
    try:
        services.leave_artist(membership.artist_profile, request.user)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
        return redirect("profiles:artist_detail", pk=pk)
    messages.success(
        request,
        _("Você saiu de “%(name)s”.") % {"name": membership.artist_profile.stage_name},
    )
    return redirect("profiles:artist_list")


@require_POST
@login_required
def artist_transfer(request, pk):
    artist = require_artist_owner(request.user, pk)
    form = TransferOwnershipForm(artist, request.POST)
    if not form.is_valid():
        messages.error(request, _("Escolha um membro do perfil."))
    else:
        new_owner = form.cleaned_data["member"].user
        services.transfer_ownership(artist, new_owner, by=request.user)
        messages.success(
            request,
            _("%(name)s agora é a pessoa responsável pelo perfil.")
            % {"name": new_owner.get_full_name()},
        )
    return redirect("profiles:artist_detail", pk=artist.pk)


# --- Vínculos com empresários ----------------------------------------------------------


@login_required
def artist_links(request, pk):
    """Tela do artista: convidar empresário, ajustar o que ele vê e revogar."""
    artist = require_artist_owner(request.user, pk)
    form = ManagerInviteForm(**post_data(request))
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            link = services.invite_manager(
                artist,
                email=data["email"],
                by=request.user,
                **{name: data[name] for name in services.FLAG_FIELDS},
            )
        except services.ProfileError as exc:
            form.add_error("email", str(exc))
        else:
            messages.success(
                request,
                _("Convite enviado para %(name)s. O vínculo vale quando a pessoa aceitar.")
                % {"name": link.manager.get_full_name()},
            )
            return redirect("profiles:artist_links", pk=artist.pk)
    links = artist.manager_links.select_related("manager", "revoked_by").order_by(
        "status", "-created_at"
    )
    return render(
        request, "profiles/artist_links.html", {"artist": artist, "links": links, "form": form}
    )


def _owned_link(request, pk, link_pk):
    artist = require_artist_owner(request.user, pk)
    return get_object_or_404(ManagerLink, pk=link_pk, artist_profile=artist)


@require_POST
@login_required
def link_flags(request, pk, link_pk):
    link = _owned_link(request, pk, link_pk)
    form = ManagerFlagsForm(request.POST)
    form.is_valid()  # só booleanos: sempre válido
    try:
        services.update_link_flags(link, by=request.user, **form.cleaned_data)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Permissões do vínculo atualizadas."))
    return redirect("profiles:artist_links", pk=pk)


@require_POST
@login_required
def link_revoke(request, pk, link_pk):
    link = _owned_link(request, pk, link_pk)
    try:
        services.revoke_link(link, by=request.user)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Vínculo revogado."))
    return redirect("profiles:artist_links", pk=pk)


@require_POST
@login_required
def link_expenses(request, pk, link_pk):
    """A própria pessoa autoriza, ou deixa de autorizar, a leitura das despesas pessoais dela."""
    artist = get_membership_or_404(request.user, pk).artist_profile
    link = get_object_or_404(ManagerLink, pk=link_pk, artist_profile=artist)
    allowed = request.POST.get("allowed") == "1"
    try:
        services.share_personal_expenses(link, by=request.user, allowed=allowed)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        text = (
            _("%(name)s agora vê as suas despesas pessoais.")
            if allowed
            else _("%(name)s não vê mais as suas despesas pessoais.")
        )
        messages.success(request, text % {"name": link.manager.get_full_name()})
    return redirect("profiles:artist_detail", pk=pk)


@login_required
def manager_links(request):
    """Tela do empresário: convites recebidos e artistas que gerencia (somente leitura)."""
    links = ManagerLink.objects.filter(
        manager=request.user, artist_profile__deleted_at__isnull=True
    ).select_related("artist_profile", "invited_by")
    return render(
        request,
        "profiles/manager_links.html",
        {
            "pending": links.filter(status=ManagerLink.Status.PENDING),
            "active": links.filter(status=ManagerLink.Status.ACTIVE),
        },
    )


def _manager_link(request, link_pk):
    # O link só existe para o próprio empresário: de outra pessoa → 404.
    return get_object_or_404(
        ManagerLink,
        pk=link_pk,
        manager=request.user,
        artist_profile__deleted_at__isnull=True,
    )


@require_POST
@login_required
def link_accept(request, link_pk):
    link = _manager_link(request, link_pk)
    try:
        services.accept_link(link, by=request.user)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            _("Agora você gerencia “%(name)s”.") % {"name": link.artist_profile.stage_name},
        )
    return redirect("profiles:manager_links")


@require_POST
@login_required
def link_decline(request, link_pk):
    link = _manager_link(request, link_pk)
    try:
        services.decline_link(link, by=request.user)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        messages.info(request, _("Convite recusado."))
    return redirect("profiles:manager_links")


# --- Participantes ---------------------------------------------------------------------


def _search(user, term):
    qs = participants_for(user).select_related("user")
    if term:
        qs = icontains_unaccent(qs, "name", term) | icontains_unaccent(qs, "email", term)
    return qs.order_by("name")


@login_required
def participant_list(request):
    term = request.GET.get("q", "").strip()
    page_obj = paginate(request, _search(request.user, term))
    for participant in page_obj.object_list:
        participant.suggestion = services.suggested_user(participant)
    return render(
        request,
        "profiles/participant_list.html",
        {"page_obj": page_obj, "q": term, "form": ParticipantForm()},
    )


@login_required
def participant_create(request):
    """
    Cadastro normal (página) e "na hora" (modal HTMX dentro de outros formulários).

    Pela modal (`profiles/partials/participant_quick_modal.html`):
    - sucesso → um `<option selected>` que o HTMX acrescenta ao `<select>` de origem, e o
      evento `participant-created` (que fecha a modal, em `js/participants.js`);
    - erro → o formulário com os erros, redirecionado (`HX-Retarget`) para a própria modal.
    """
    form = ParticipantForm(**post_data(request))
    if request.method == "POST" and form.is_valid():
        participant = services.create_participant(by=request.user, **form.cleaned_data)
        if request.htmx:
            response = render(
                request,
                "profiles/partials/participant_option.html",
                {"participant": participant, "selected": True},
            )
            return trigger_client_event(
                response, "participant-created", {"id": participant.pk, "name": participant.name}
            )
        messages.success(request, _("Participante cadastrado."))
        return redirect("profiles:participant_list")
    if request.htmx:
        response = render(request, "profiles/partials/participant_quick_form.html", {"form": form})
        return reswap(retarget(response, "#participant-quick-form"), "outerHTML")
    return render(request, "profiles/participant_form.html", {"form": form, "is_new": True})


@login_required
def participant_edit(request, pk):
    participant = get_object_or_404(participants_for(request.user), pk=pk)
    form = ParticipantForm(**post_data(request), instance=participant)
    if request.method == "POST" and form.is_valid():
        services.update_participant(participant, **form.cleaned_data)
        messages.success(request, _("Participante atualizado."))
        return redirect("profiles:participant_list")
    return render(
        request,
        "profiles/participant_form.html",
        {"form": form, "participant": participant, "is_new": False},
    )


@require_POST
@login_required
def participant_delete(request, pk):
    participant = get_object_or_404(participants_for(request.user), pk=pk)
    try:
        participant.delete()
    except ProtectedError:
        # A partir das fases de créditos/direitos, participantes em uso ficam protegidos.
        messages.error(
            request,
            _("Este participante está em uso (créditos, direitos ou despesas) e não pode sair."),
        )
    else:
        messages.success(request, _("Participante excluído."))
    return redirect("profiles:participant_list")


@require_POST
@login_required
def participant_link(request, pk):
    participant = get_object_or_404(participants_for(request.user), pk=pk)
    try:
        services.link_participant(participant, by=request.user)
    except services.ProfileError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            _("%(name)s foi vinculado à conta de %(email)s.")
            % {"name": participant.name, "email": participant.user.email},
        )
    return redirect("profiles:participant_list")


@require_POST
@login_required
def participant_unlink(request, pk):
    participant = get_object_or_404(participants_for(request.user), pk=pk)
    services.unlink_participant(participant, by=request.user)
    messages.success(request, _("Vínculo com a conta desfeito."))
    return redirect("profiles:participant_list")


@require_GET
@login_required
def participant_search(request):
    """
    Busca para selects/autocomplete (HTMX), reutilizada nas fases 04 e 14.

    Devolve até 20 `<option>`. `?q=` vazio lista os primeiros 20 em ordem alfabética.
    """
    term = request.GET.get("q", "").strip()
    participants = _search(request.user, term)[:20]
    return render(
        request,
        "profiles/partials/participant_options.html",
        {"participants": participants},
    )
