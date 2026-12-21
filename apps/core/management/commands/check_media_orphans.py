"""
Lista arquivos em MEDIA_ROOT que nenhum registro do banco aponta.

    python manage.py check_media_orphans

Somente leitura: não apaga nada. Um arquivo enviado enquanto o comando roda pode aparecer
na lista por engano; por isso, quem decide apagar é a pessoa.
"""

from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db.models import FileField
from django.template.defaultfilters import filesizeformat


def referenced_files() -> set[str]:
    """
    Nomes guardados em qualquer `FileField`/`ImageField` do projeto.

    Percorre todos os modelos em vez de uma lista fixa: um app novo com arquivos já é
    considerado. `_base_manager` inclui os itens da lixeira, cujos arquivos ainda valem.
    """
    names = set()
    for model in apps.get_models():
        for field in model._meta.get_fields():
            if isinstance(field, FileField):
                names.update(model._base_manager.values_list(field.name, flat=True))
    return names - {"", None}


class Command(BaseCommand):
    help = "Lista arquivos de MEDIA_ROOT sem registro no banco (não apaga nada)."

    def handle(self, *args, **options):
        root = Path(settings.MEDIA_ROOT)
        known = referenced_files()
        # as_posix: o banco guarda "/" mesmo no Windows.
        orphans = sorted(
            (path.relative_to(root).as_posix(), path.stat().st_size)
            for path in root.rglob("*")
            if path.is_file() and path.relative_to(root).as_posix() not in known
        )
        for name, size in orphans:
            self.stdout.write(f"{name} ({filesizeformat(size)})")
        total = filesizeformat(sum(size for _name, size in orphans))
        self.stdout.write(self.style.SUCCESS(f"{len(orphans)} arquivo(s) sem registro, {total}."))
