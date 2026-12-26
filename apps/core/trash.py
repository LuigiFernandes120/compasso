"""
Registro dos modelos que têm lixeira.

Cada app registra seus modelos com exclusão lógica (geralmente no `ready()` do
`AppConfig`). Dois consumidores usam este registro:

- o comando `purge_trash`, que apaga de vez o que está na lixeira há mais de 30 dias;
- a tela "Lixeira" (fase 04), que lista o que o usuário pode restaurar.

Por que um registro em vez de descobrir sozinho todos os `SoftDeleteModel`? Porque cada
modelo precisa dizer **quem** vê e restaura os próprios itens (regra de permissão), e
essa regra só o app dono conhece.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.db.models import Model, QuerySet

from .models import SoftDeleteModel

# Prazo da lixeira (D-027), usado pelo `purge_trash` e mostrado na tela.
RETENTION_DAYS = 30
# Palavra digitada para confirmar o que não tem volta (excluir de vez, excluir a conta).
CONFIRM_WORD = "EXCLUIR"


def _deny_all(user, obj) -> bool:
    # Padrão seguro: se o app não disse quem pode restaurar, ninguém pode pela tela.
    return False


@dataclass(frozen=True)
class TrashEntry:
    """Como um modelo aparece na lixeira."""

    model: type[SoftDeleteModel]
    label: str
    # Recebe o usuário e devolve os itens da lixeira que ele enxerga.
    queryset_for: Callable[[object], QuerySet]
    # Recebe (usuário, objeto) e diz se ele pode restaurá-lo.
    can_restore: Callable[[object, Model], bool]
    # Restaura (objeto, usuário). O app pode usar o próprio serviço, para registrar quem fez.
    restore: Callable[[Model, object], None]

    @property
    def key(self) -> str:
        """Identifica o modelo nas URLs da lixeira (ex.: "compositions.composition")."""
        return self.model._meta.label_lower

    def deleted_queryset(self) -> QuerySet:
        """Todos os itens deste modelo que estão na lixeira (sem filtro de usuário)."""
        return self.model.all_objects.deleted()


class TrashRegistry:
    def __init__(self):
        # dict mantém a ordem de registro, que é a ordem exibida e a do expurgo.
        self._entries: dict[type[Model], TrashEntry] = {}

    def register(self, model, *, label=None, queryset_for=None, can_restore=None, restore=None):
        if not issubclass(model, SoftDeleteModel):
            raise TypeError(f"{model.__name__} precisa herdar de SoftDeleteModel.")
        if model in self._entries:
            raise ValueError(f"{model.__name__} já está registrado na lixeira.")

        def default_queryset(user):
            # Sem regra própria, ninguém vê nada pela tela (o expurgo continua valendo).
            return model.all_objects.none()

        entry = TrashEntry(
            model=model,
            label=str(label or model._meta.verbose_name_plural),
            queryset_for=queryset_for or default_queryset,
            can_restore=can_restore or _deny_all,
            restore=restore or (lambda obj, user: obj.restore()),
        )
        self._entries[model] = entry
        return entry

    def unregister(self, model):
        self._entries.pop(model, None)

    def get(self, model) -> TrashEntry | None:
        return self._entries.get(model)

    def get_by_key(self, key: str) -> TrashEntry | None:
        return next((entry for entry in self._entries.values() if entry.key == key), None)

    def entries(self) -> list[TrashEntry]:
        return list(self._entries.values())


registry = TrashRegistry()
