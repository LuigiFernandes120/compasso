"""
Exclusão da conta (D-078; o porquê de cada escolha está em `docs/lgpd.md`).

O registro de `User` não é apagado: ele assina comentários, versões e pagamentos que são de
outras pessoas. Em vez disso, perde tudo o que identifica alguém. O que é só da pessoa sai do
banco, e o que ela tinha sozinha vai para a lixeira e some com o `purge_trash`.

Antes, é preciso decidir o destino do que ela divide com outros (`pending_items`).
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils.translation import gettext as _

from apps.compositions import services as compositions
from apps.compositions.models import Composition
from apps.finance.models import Expense
from apps.notifications.models import Notification
from apps.profiles import services as profiles
from apps.profiles.models import ArtistMember, ArtistProfile, ManagerLink, Participant
from apps.projects import services as projects
from apps.projects.models import ActivityLog, Invitation, Membership, Project
from apps.projects.permissions import Role
from apps.rights.services import return_pending_splits
from apps.streaming.models import ImportBatch
from apps.workflow.models import Task

from .models import REMOVED_DOMAIN

User = get_user_model()

COMPOSITION, PROJECT, ARTIST = "composition", "project", "artist"
MODELS = {COMPOSITION: Composition, PROJECT: Project, ARTIST: ArtistProfile}


class DeletionError(Exception):
    """Exclusão recusada; `str(exc)` é a mensagem para a tela."""


# --- Pendências ------------------------------------------------------------------------


@dataclass(frozen=True)
class OwnedItem:
    """Algo que a pessoa possui, com quem mais tem acesso por ser membro."""

    kind: str
    object: object
    others: list  # contas dos outros membros

    @property
    def label(self) -> str:
        return MODELS[self.kind]._meta.verbose_name

    @property
    def candidates(self) -> list:
        """Quem pode receber a propriedade: uma conta desativada não cuidaria do item."""
        return [person for person in self.others if person.is_active]


def _members(model, field: str, ids, user) -> dict[int, set]:
    """Id do alvo → ids dos outros membros, numa consulta só."""
    rows = model.objects.filter(**{f"{field}__in": ids}).exclude(user=user)
    found = defaultdict(set)
    for target, person in rows.values_list(field, "user"):
        found[target].add(person)
    return found


def _others(kind: str, objects: list, user) -> dict[int, set]:
    """Id do item → ids de quem mais tem acesso a ele por ser membro."""
    ids = [obj.pk for obj in objects]
    if kind == ARTIST:
        return _members(ArtistMember, "artist_profile", ids, user)
    others = _members(Membership, kind, ids, user)
    if kind == COMPOSITION:
        # Quem está no projeto trabalha na música, mesmo sem papel direto nela.
        grouped = [obj for obj in objects if obj.project_id and not obj.project.is_deleted]
        team = _members(Membership, "project", {obj.project_id for obj in grouped}, user)
        for obj in grouped:
            others[obj.pk] |= team[obj.project_id]
    return others


def owned_items(user) -> list[OwnedItem]:
    """O que `user` possui fora da lixeira."""
    member = {"memberships__user": user, "memberships__role": Role.OWNER}
    owned = {
        PROJECT: Project.objects.filter(**member),
        COMPOSITION: Composition.objects.filter(**member).select_related("project"),
        ARTIST: ArtistProfile.objects.filter(
            memberships__user=user, memberships__role=ArtistMember.Role.OWNER
        ),
    }
    # Listas inteiras de uma vez: uma consulta por item pesaria para quem tem muitas músicas.
    owned = {kind: list(found.order_by("pk")) for kind, found in owned.items()}
    others = {kind: _others(kind, objects, user) for kind, objects in owned.items()}
    involved = {pk for by_item in others.values() for people in by_item.values() for pk in people}
    people = User.objects.filter(pk__in=involved).select_related("profile")
    people = list(people.order_by("full_name", "pk"))
    return [
        OwnedItem(kind, obj, [person for person in people if person.pk in others[kind][obj.pk]])
        for kind, objects in owned.items()
        for obj in objects
    ]


def pending_items(user) -> list[OwnedItem]:
    """O que impede a exclusão: a pessoa é dona, e há mais gente."""
    return [item for item in owned_items(user) if item.others]


def _pending(user, kind: str, pk) -> OwnedItem:
    for item in pending_items(user):
        if (item.kind, str(item.object.pk)) == (kind, str(pk)):
            return item
    raise Http404


@transaction.atomic
def transfer_item(user, kind: str, pk, to_pk) -> OwnedItem:
    """Passa a propriedade a outro membro. As regras são as dos serviços de cada app."""
    item = _pending(user, kind, pk)
    to = next((person for person in item.candidates if str(person.pk) == str(to_pk)), None)
    if to is None:
        raise DeletionError(_("Escolha quem vai receber o item."))
    if kind == ARTIST:
        profiles.transfer_ownership(item.object, to, by=user)
        return item
    if not Membership.objects.filter(**{kind: item.object}, user=to).exists():
        # Só tinha acesso pelo projeto: a propriedade exige um papel direto.
        projects.add_member(item.object, user=to, role=Role.ADMIN, by=user)
    projects.transfer_ownership(item.object, to=to, by=user)
    return item


def discard_item(user, kind: str, pk) -> OwnedItem:
    """Envia para a lixeira algo que outros também usam: a escolha é explícita, item a item."""
    item = _pending(user, kind, pk)
    trash = {
        COMPOSITION: compositions.trash_composition,
        PROJECT: projects.trash_project,
        ARTIST: profiles.trash_artist,
    }[kind]
    trash(item.object, by=user)
    return item


# --- Exclusão --------------------------------------------------------------------------


def _delete_file(field_file) -> None:
    """Apaga o arquivo depois do commit; antes, um erro deixaria o registro sem ele."""
    if field_file:
        name, storage = field_file.name, field_file.storage
        transaction.on_commit(lambda: storage.delete(name))


def _trash_solo_items(user) -> None:
    # Travados antes de conferir: quem aceitar um convite agora espera, e já encontra o item
    # na lixeira. Sem isso, a pessoa entraria numa música sem dono.
    items = owned_items(user)
    for kind, model in MODELS.items():
        keys = [item.object.pk for item in items if item.kind == kind]
        list(model.all_objects.select_for_update().filter(pk__in=keys).order_by("pk"))
    items = owned_items(user)
    if any(item.others for item in items):
        raise DeletionError(
            _("Ainda há itens compartilhados. Transfira ou descarte cada um antes de continuar.")
        )
    for item in items:
        if item.kind == ARTIST:
            # A foto de um artista solo costuma ser a da própria pessoa: não espera 30 dias.
            _delete_file(item.object.photo)
            item.object.photo, item.object.is_public = "", False
            item.object.save(update_fields=["photo", "is_public", "updated_at"])
        item.object.soft_delete()


def _rename_in_texts(user, names: Iterable[str], removed: str) -> None:
    """
    Tira o nome dos textos já prontos que outras pessoas leem: atividades e notificações.

    Só mexe em registros ligados à conta por chave, nunca numa busca por nome, que atingiria
    homônimos. Se a pessoa mudou de nome depois, o texto tem um nome que não conhecemos: ele
    dá lugar ao tipo do evento.
    """
    names = sorted((name for name in names if name), key=len, reverse=True)

    def without_prefix(text: str) -> str | None:
        name = next((name for name in names if text.startswith(f"{name} ")), None)
        return None if name is None else f"{removed}{text[len(name) :]}"

    events = list(ActivityLog.objects.filter(Q(actor=user) | Q(data__user=user.pk)))
    for event in events:
        if event.actor_id == user.pk:
            event.summary = without_prefix(event.summary) or (
                f"{removed}: {event.get_verb_display().lower()}"
            )
        else:
            # "Bruno adicionou Ana como Editor": o nome citado é o último do texto.
            name = next((name for name in names if f" {name}" in event.summary), None)
            if name and (event.verb != event.Verb.TASK_ASSIGNED or event.summary.endswith(name)):
                before, _sep, after = event.summary.rpartition(name)
                event.summary = f"{before}{removed}{after}"
            else:
                actor = projects.person_name(event.actor)
                event.summary = f"{actor}: {event.get_verb_display().lower()}"
        event.summary = event.summary[:255]
    ActivityLog.objects.bulk_update(events, ["summary"], batch_size=500)

    # O aviso de pagamento é o único que não começa pelo nome de quem agiu.
    notices = list(Notification.objects.filter(actor=user).exclude(kind=Notification.Kind.PAYMENT))
    for notice in notices:
        notice.title = (without_prefix(notice.title) or notice.get_kind_display())[:255]
    Notification.objects.bulk_update(notices, ["title"], batch_size=500)


def _remove_private_records(user, email: str) -> None:
    """O que só interessa à própria pessoa, ou só existia por causa da conta."""
    Notification.objects.filter(recipient=user).delete()
    # Inclui as da lixeira. Os sinais de cada app apagam os comprovantes e as planilhas.
    Expense.all_objects.filter(owner=user, scope=Expense.Scope.PERSONAL).hard_delete()
    ImportBatch.objects.filter(user=user).delete()

    Membership.objects.filter(user=user).delete()
    ArtistMember.objects.filter(user=user).delete()
    ManagerLink.objects.filter(manager=user).delete()
    pending = Invitation.objects.filter(status=Invitation.Status.PENDING)
    pending.filter(Q(invited_by=user) | Q(email__iexact=email)).delete()
    # Uma tarefa feita continua no nome (anônimo) de quem a fez; uma aberta precisa de alguém.
    Task.all_objects.filter(assignee=user).open().update(assignee=None)

    return_pending_splits(user)
    # O nome nos créditos fica: é a autoria da obra, escrita por quem fez o registro. O vínculo
    # com a conta foi confirmado, então o e-mail é mesmo desta pessoa.
    Participant.objects.filter(user=user).update(user=None, email="")
    profiles.delete_unused_participants([user])
    Participant.objects.filter(created_by=user, user__isnull=True).update(email="")


def _anonymize(user, email: str, removed: str) -> None:
    anonymous = f"removido-{user.pk}@{REMOVED_DOMAIN}"
    Invitation.objects.filter(email__iexact=email).update(email=anonymous)
    # O histórico do Admin guarda o e-mail como texto.
    LogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(User), object_id=str(user.pk)
    ).update(object_repr=anonymous)

    profile = user.profile
    _delete_file(profile.avatar)
    profile.display_name, profile.bio = removed, ""
    profile.avatar, profile.functions = "", []
    profile.save()

    user.email, user.full_name = anonymous, removed
    user.is_active = user.is_staff = user.is_superuser = False
    user.last_login = None
    # Também encerra as outras sessões: elas valem só enquanto a senha for a mesma.
    user.set_unusable_password()
    user.save()
    user.groups.clear()
    user.user_permissions.clear()


@transaction.atomic
def delete_account(user) -> None:
    """
    Exclui a conta de `user`. Recusa (`DeletionError`) se houver itens compartilhados.

    Repetir não faz nada: dois cliques, ou duas abas, terminam no mesmo resultado.
    """
    user = User.objects.select_for_update().get(pk=user.pk)
    if user.is_removed:
        return
    removed, email = _("Usuário removido"), user.email
    names = {user.profile.display_name, user.full_name}

    _trash_solo_items(user)
    _rename_in_texts(user, names, removed)
    _remove_private_records(user, email)
    _anonymize(user, email, removed)
