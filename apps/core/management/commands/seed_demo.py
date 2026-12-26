"""
Popula o banco com dados fictícios, para conhecer o sistema e fazer capturas de tela.

    python manage.py seed_demo           # cria (não faz nada se já existirem)
    python manage.py seed_demo --reset   # apaga os da demonstração e cria de novo
    python manage.py seed_demo --clear   # só apaga

Só funciona com DEBUG=True: as contas têm senha conhecida, e uma delas é superusuária.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import ProtectedError

from apps.core.demo import DEMO_PASSWORD, demo_email
from apps.core.demo.build import build
from apps.core.demo.reset import clear as clear_demo
from apps.core.demo.reset import demo_users


class Command(BaseCommand):
    help = "Cria dados de demonstração (só com DEBUG=True)."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument(
            "--reset", action="store_true", help="Apaga os dados de demonstração e cria de novo."
        )
        group.add_argument(
            "--clear", action="store_true", help="Só apaga os dados de demonstração."
        )

    def handle(self, *args, reset, clear, **options):
        if not settings.DEBUG:
            raise CommandError("O seed_demo só roda em desenvolvimento, com DEBUG=True.")
        if reset or clear:
            self._clear()
        if clear:
            return
        if demo_users().exists():
            self.stdout.write("Os dados de demonstração já existem. Use --reset para refazê-los.")
        else:
            self.stdout.write("Criando os dados de demonstração...")
            for label, count in build().items():
                self.stdout.write(f"  {label}: {count}")
            self.stdout.write(self.style.SUCCESS("Pronto."))
        self.stdout.write(f"\nSenha de todas as contas (só para uso local): {DEMO_PASSWORD}")
        for name, about in (
            ("ana", "artista e compositora"),
            ("bruno", "produtor"),
            ("carla", "empresária"),
            ("admin", "administração, em /admin/"),
        ):
            self.stdout.write(f"  {demo_email(name)}: {about}")

    def _clear(self):
        try:
            count = clear_demo()
        except ProtectedError as exc:
            raise CommandError(
                "Nada foi apagado: contas de verdade usam dados da demonstração "
                f"(ou o contrário). Resolva isso pelas telas antes. Detalhe: {exc.args[0]}"
            ) from exc
        self.stdout.write(f"Contas de demonstração apagadas, com tudo o que era delas: {count}.")
