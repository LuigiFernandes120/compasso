"""
Modelos abstratos reutilizados por todos os apps.

- `TimeStampedModel`: datas de criação e de última alteração.
- `SoftDeleteModel`: exclusão lógica (lixeira de 30 dias, D-027).

Os dois são independentes de propósito: um modelo com lixeira declara as duas bases,
por exemplo `class Composition(TimeStampedModel, SoftDeleteModel)`. Assim um modelo
que não precisa de lixeira não carrega `deleted_at` nem os managers especiais.
"""

from datetime import timedelta

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class TimeStampedModel(models.Model):
    """Base de quase todos os modelos (ver docs/modelo-de-dados.md)."""

    created_at = models.DateTimeField(_("criado em"), auto_now_add=True)
    updated_at = models.DateTimeField(_("atualizado em"), auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    """
    QuerySet que entende a lixeira.

    `delete()` em lote **não apaga**: só marca `deleted_at`. Para apagar de verdade
    (usado pelo `purge_trash`) existe `hard_delete()`, com nome explícito para que
    ninguém remova dados definitivamente por engano.
    """

    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def deleted(self):
        return self.filter(deleted_at__isnull=False)

    def delete(self):
        # `update` grava direto no banco, sem chamar `save()` de cada objeto: é o
        # comportamento esperado de uma operação em lote. Devolve a quantidade marcada.
        return self.update(deleted_at=timezone.now())

    delete.queryset_only = True

    def restore(self):
        return self.update(deleted_at=None)

    restore.queryset_only = True

    def hard_delete(self):
        """Apaga definitivamente (inclusive em cascata), como o `delete()` padrão do Django."""
        return super().delete()

    hard_delete.queryset_only = True

    def older_than(self, days):
        """Itens excluídos há mais de `days` dias (base do `purge_trash`)."""
        limit = timezone.now() - timedelta(days=days)
        return self.filter(deleted_at__lt=limit)


class AliveManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    """Manager padrão: esconde o que está na lixeira."""

    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class SoftDeleteModel(models.Model):
    """
    Exclusão lógica: o item vai para a lixeira e pode ser restaurado por 30 dias.

    - `objects` (manager padrão) mostra só os itens vivos. Como é o primeiro manager
      declarado, também é o usado pelo Admin, pelos relacionamentos reversos e pelos
      formulários: um item na lixeira some de todo lugar sem filtro extra.
    - `all_objects` mostra tudo (vivos e na lixeira), para a tela de lixeira e o expurgo.
    """

    deleted_at = models.DateTimeField(_("excluído em"), null=True, blank=True, db_index=True)

    objects = AliveManager()
    all_objects = SoftDeleteQuerySet.as_manager()

    class Meta:
        abstract = True

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    def soft_delete(self):
        self.deleted_at = timezone.now()
        # `update_fields` evita sobrescrever alterações feitas por outra requisição
        # nos demais campos entre a leitura e esta gravação.
        self.save(update_fields=["deleted_at"])

    def restore(self):
        self.deleted_at = None
        self.save(update_fields=["deleted_at"])

    def delete(self, using=None, keep_parents=False):
        """`obj.delete()` manda para a lixeira; use `hard_delete()` para apagar de fato."""
        self.soft_delete()
        # Mesmo formato de retorno do `delete()` do Django: (total, {label: total}).
        return 1, {self._meta.label: 1}

    def hard_delete(self, using=None, keep_parents=False):
        return super().delete(using=using, keep_parents=keep_parents)
