"""
Escopos da visão geral: de quem são as receitas e as despesas somadas.

Cada escopo chega aos relatórios como consultas já filtradas pelo que a pessoa pode ver.
"""

from dataclasses import dataclass, field

from django.db.models import Q, QuerySet
from django.utils.translation import gettext as _

from apps.compositions.models import Composition
from apps.projects.permissions import Action, action_q
from apps.rights.models import RevenueDistribution
from apps.rights.selectors import distributions_of

from .models import Expense
from .permissions import artists_with_finance, projects_with_finance, releases_with_finance

PERSONAL = "pessoal"
ARTIST, RELEASE, PROJECT = "artista", "lancamento", "projeto"
Status = RevenueDistribution.Status


@dataclass(frozen=True)
class Scope:
    key: str  # valor em `?escopo=`: "pessoal" ou "lancamento:12"
    label: str
    expenses: QuerySet
    income: QuerySet  # partes de receita; somá-las dá o líquido em reais (DA-109)
    income_date: str = "entry__period_start"
    # Só no pessoal: o que ainda não foi pago à pessoa.
    receivable: QuerySet | None = None
    # Músicas cujas receitas ficaram de fora por falta de acesso ao financeiro delas.
    hidden_tracks: int = field(default=0, compare=False)

    @property
    def is_personal(self) -> bool:
        return self.key == PERSONAL


def personal(user) -> Scope:
    mine = distributions_of(user)
    return Scope(
        key=PERSONAL,
        label=_("Pessoal"),
        expenses=Expense.objects.filter(scope=Expense.Scope.PERSONAL, owner=user),
        # O dinheiro entra na data do pagamento, e não no período da receita.
        income=mine.filter(status=Status.PAID),
        income_date="paid_at",
        receivable=mine.filter(status=Status.PENDING),
    )


def _shared(user, key: str, label: str, expenses: QuerySet, songs: Q) -> Scope:
    # Pelas chaves: um filtro por relação "muitos" repetiria a música.
    songs = Composition.objects.filter(pk__in=Composition.objects.filter(songs).values("pk"))
    allowed = songs.filter(action_q(user, Action.VIEW_FINANCE))
    return Scope(
        key=key,
        label=label,
        expenses=expenses,
        income=RevenueDistribution.objects.filter(entry__composition__in=allowed),
        hidden_tracks=songs.count() - allowed.count(),
    )


def for_release(user, release) -> Scope:
    return _shared(
        user,
        f"{RELEASE}:{release.pk}",
        release.title,
        Expense.objects.filter(release=release),
        Q(release_tracks__release=release),
    )


def for_project(user, project) -> Scope:
    return _shared(
        user,
        f"{PROJECT}:{project.pk}",
        project.name,
        Expense.objects.filter(project=project),
        Q(project=project),
    )


def for_artist(user, artist) -> Scope:
    """Todos os lançamentos do artista, mais as músicas dele ainda não lançadas."""
    return _shared(
        user,
        f"{ARTIST}:{artist.pk}",
        artist.stage_name,
        Expense.objects.filter(release__artist_profile=artist, release__deleted_at__isnull=True),
        Q(artist_profiles=artist)
        | Q(
            release_tracks__release__artist_profile=artist,
            release_tracks__release__deleted_at__isnull=True,
        ),
    )


def choices(user) -> list:
    """Opções do seletor, agrupadas; só o que a pessoa pode ver."""
    releases = releases_with_finance(user).select_related("artist_profile").order_by("title", "pk")
    groups = [
        (
            _("Perfis artísticos"),
            [
                (f"{ARTIST}:{artist.pk}", artist.stage_name)
                for artist in artists_with_finance(user).order_by("stage_name", "pk")
            ],
        ),
        (
            _("Lançamentos"),
            [
                (f"{RELEASE}:{item.pk}", f"{item.title} ({item.artist_profile})")
                for item in releases
            ],
        ),
        (
            _("Projetos"),
            [
                (f"{PROJECT}:{project.pk}", project.name)
                for project in projects_with_finance(user).order_by("name", "pk")
            ],
        ),
    ]
    return [(PERSONAL, _("Pessoal")), *(group for group in groups if group[1])]


def resolve(user, key: str) -> Scope:
    """Escopo de uma chave já validada por `choices`."""
    if key == PERSONAL:
        return personal(user)
    kind, _separator, pk = key.partition(":")
    queryset, build = {
        ARTIST: (artists_with_finance, for_artist),
        RELEASE: (releases_with_finance, for_release),
        PROJECT: (projects_with_finance, for_project),
    }[kind]
    return build(user, queryset(user).get(pk=pk))
