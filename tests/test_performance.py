"""
Número máximo de consultas das telas principais, com os dados de demonstração (fase 20).

O limite fica um pouco acima do medido (docs/desempenho.md): uma consulta nova passa, mas uma
por linha da lista (N+1) estoura. `test_does_not_grow` confere isso de outro jeito, dobrando os
dados.
"""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.compositions.tests.factories import CompositionFactory
from apps.profiles.models import ArtistProfile
from apps.workflow import services as workflow

pytestmark = pytest.mark.django_db

LIMITS = {
    "core:home": 13,
    "compositions:list": 10,
    "projects:list": 8,
    "workflow:task_list": 9,
    "releases:list": 9,
    "streaming:dashboard": 16,
    "notifications:calendar": 8,
    "notifications:list": 9,
    "finance:overview": 12,
    "finance:expenses": 10,
    "rights:earnings": 10,
    "rights:report": 14,
    "accounts:delete": 14,
}


@pytest.fixture
def ana_client(client, demo):
    client.force_login(demo.users["ana"])
    # A primeira visita grava a sessão; as medidas começam depois dela.
    client.get(reverse("core:terms"))
    return client


@pytest.mark.parametrize(("name", "limit"), LIMITS.items())
def test_list_screens(ana_client, django_assert_max_num_queries, name, limit):
    with django_assert_max_num_queries(limit):
        assert ana_client.get(reverse(name)).status_code == 200


@pytest.mark.parametrize("tab", ["resumo", "tarefas", "metricas", "direitos", "atividade"])
def test_composition_detail(ana_client, demo, django_assert_max_num_queries, tab):
    url = reverse("compositions:tab", args=[demo.songs["janela"].pk, tab])

    with django_assert_max_num_queries(20):
        assert ana_client.get(url).status_code == 200


@pytest.mark.parametrize(
    "name", ["core:home", "compositions:list", "workflow:task_list", "accounts:delete"]
)
def test_does_not_grow(ana_client, demo, name):
    def count() -> int:
        with CaptureQueriesContext(
            connection,
        ) as queries:
            ana_client.get(reverse(name))
        return len(queries)

    before = count()
    ana, solo = demo.users["ana"], ArtistProfile.objects.get(stage_name="Ana Ribeiro")
    for number in range(15):
        song = CompositionFactory(by=ana, title=f"Nova {number}", artist_profiles=[solo])
        workflow.create_task(song, by=ana, title="Gravar", assignee=ana)

    assert count() == before


def test_activity_of_a_project_uses_the_indexes(ana_client, demo):
    """O `OR` entre a atividade e a composição obrigava a ler a tabela inteira."""
    url = reverse("projects:activity", args=[demo.projects["ep"].pk])

    with CaptureQueriesContext(connection) as queries:
        ana_client.get(url)

    page = next(q["sql"] for q in queries if '"summary"' in q["sql"] and "LIMIT 20" in q["sql"])
    assert '"compositions_composition"."project_id" =' not in page
