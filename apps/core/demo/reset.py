"""Limpeza da demonstração: apaga de vez o que é das contas `@demo.compasso.test`."""

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from apps.compositions.models import Composition, Tag
from apps.finance.models import Expense
from apps.notifications.models import Notification
from apps.profiles.models import ArtistMember, ArtistProfile, ManagerLink, Participant, Profile
from apps.projects.models import Invitation, Membership, Project
from apps.streaming.models import ImportBatch

from . import DEMO_DOMAIN

User = get_user_model()


def demo_users():
    return User.objects.filter(email__iendswith=f"@{DEMO_DOMAIN}")


@transaction.atomic
def clear() -> int:
    """
    Apaga as contas e tudo o que elas possuem; devolve quantas contas saíram.

    Vai das folhas para a raiz, porque as chaves para `User` e `Participant` são PROTECT. É essa
    proteção que dá segurança: se uma conta de verdade depender de algo da demonstração (um
    comentário na música dela, por exemplo), o banco recusa e **nada** é apagado.
    """
    users = list(demo_users())
    if not users:
        return 0
    songs = Composition.all_objects.filter(memberships__user__in=users, memberships__role="owner")
    tags = list(Tag.objects.filter(compositions__in=songs).values_list("pk", flat=True))

    Notification.objects.filter(Q(recipient__in=users) | Q(actor__in=users)).delete()
    Expense.all_objects.filter(owner__in=users).hard_delete()
    # `pk__in`: o Django não apaga em lote uma consulta com junções e DISTINCT.
    for model, member in (
        (Composition, "memberships"),
        (Project, "memberships"),
        (ArtistProfile, "memberships"),
    ):
        owned = model.all_objects.filter(
            **{f"{member}__user__in": users, f"{member}__role": "owner"}
        )
        model.all_objects.filter(pk__in=list(owned.values_list("pk", flat=True))).hard_delete()
    ImportBatch.objects.filter(user__in=users).delete()
    # Acessos ao que é de outras pessoas, dados durante o uso da demonstração.
    Membership.objects.filter(user__in=users).delete()
    ArtistMember.objects.filter(user__in=users).delete()
    ManagerLink.objects.filter(Q(manager__in=users) | Q(invited_by__in=users)).delete()
    Invitation.objects.filter(Q(invited_by__in=users) | Q(accepted_by__in=users)).delete()
    Participant.objects.filter(user__in=users).exclude(created_by__in=users).update(user=None)
    Participant.objects.filter(created_by__in=users).delete()
    Profile.objects.filter(user__in=users).delete()
    User.objects.filter(pk__in=[user.pk for user in users]).delete()
    # Só as tags que ficaram sem nenhuma música.
    Tag.objects.filter(pk__in=tags, compositions__isnull=True).delete()
    return len(users)
