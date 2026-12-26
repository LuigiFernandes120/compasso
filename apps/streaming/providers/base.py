"""Contrato de um provedor de métricas."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from ..models import MetricType
from ..periods import Granularity


@dataclass(frozen=True)
class MetricData:
    """Um valor vindo da plataforma: os argumentos de `services.set_metric`, sem o alvo."""

    metric: MetricType
    period_start: date
    value: int
    granularity: Granularity = Granularity.MONTH


class ProviderNotConfiguredError(Exception):
    """O provedor não tem credenciais ou ainda não foi implementado."""


class StreamingProvider(ABC):
    slug: str  # o mesmo de `Platform.slug`
    display_name: str
    # Métricas que a plataforma informa; quem chama não pede as demais.
    capabilities: frozenset[MetricType] = frozenset()

    @abstractmethod
    def is_configured(self) -> bool:
        """Se há credenciais para usar o provedor. Não deve acessar a rede."""

    @abstractmethod
    def fetch_metrics(self, target, start: date, end: date) -> Iterable[MetricData]:
        """
        Valores **do período** (não acumulados) de uma composição ou perfil artístico, entre
        `start` e `end`. Período sem dado não é devolvido: nunca é zero.
        """
