"""
Gera `docs/er.md`, o diagrama entidade-relacionamento, a partir dos modelos do Django.

    python scripts/generate_er.py           # grava o arquivo
    python scripts/generate_er.py --check   # só confere: sai com erro se estiver desatualizado

Lê os modelos por introspecção (`apps.get_models()`), sem abrir o banco e sem dependências além
do próprio Django. Um teste (`tests/test_docs.py`) roda a conferência: mudar um modelo sem gerar
o diagrama de novo falha na suíte.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "docs" / "er.md"

HEADER = """\
# Diagrama entidade-relacionamento

> Arquivo gerado por `python scripts/generate_er.py`. Não edite à mão: mude os modelos e gere de
> novo. O significado de cada campo e as regras estão em [`modelo-de-dados.md`](modelo-de-dados.md).

Como ler: `PK` é a chave primária, `FK` uma chave estrangeira e `UK` um valor único; `"nulo"`
marca o campo que aceita ficar vazio no banco. Uma entidade desenhada sem campos pertence a outro
app e aparece só pela ligação. Todas as tabelas têm `id`, e quase todas `created_at` e
`updated_at`, omitidos dos diagramas.
"""

# Repetidos em quase toda tabela: só fariam volume.
OMITTED = {"id", "created_at", "updated_at"}


def our_apps():
    from django.apps import apps

    # O app auxiliar dos testes (`apps.core.tests.testapp`) fica de fora.
    return [
        config
        for config in apps.get_app_configs()
        if config.name.startswith("apps.") and ".tests." not in config.name
    ]


def concrete_fields(model):
    return [field for field in model._meta.local_fields if field.name not in OMITTED]


def entity(model) -> list[str]:
    lines = [f"    {model.__name__} {{"]
    for field in concrete_fields(model):
        kind = field.get_internal_type().removesuffix("Field")
        key = " FK" if field.is_relation else " UK" if field.unique else ""
        null = ' "nulo"' if field.null else ""
        lines.append(f"        {kind} {field.name}{key}{null}")
    return [*lines, "    }"]


def relations(model) -> list[str]:
    """As ligações que saem de `model`: do lado "um" para o lado "muitos"."""
    lines = []
    for field in concrete_fields(model):
        if not field.is_relation:
            continue
        one = "|o" if field.null else "||"
        many = "o|" if field.one_to_one else "o{"
        lines.append(
            f"    {field.related_model.__name__} {one}--{many} {model.__name__} : {field.name}"
        )
    for field in model._meta.local_many_to_many:
        lines.append(f"    {model.__name__} }}o--o{{ {field.related_model.__name__} : {field.name}")
    return lines


def diagram(lines) -> str:
    return "\n".join(["```mermaid", "erDiagram", *lines, "```"])


def render() -> str:
    configs = [config for config in our_apps() if list(config.get_models())]
    models = [model for config in configs for model in config.get_models()]
    links = [line for model in models for line in relations(model)]
    parts = [
        HEADER,
        f"São {len(models)} modelos em {len(configs)} apps, com {len(links)} ligações.\n",
        "## Visão geral\n",
        "Só as ligações dentro do domínio; as chaves para `User` (quem criou, quem mudou) ficam\n"
        "nos diagramas de cada app.\n",
        diagram(line for line in links if not line.lstrip().startswith("User ")),
    ]
    for config in configs:
        lines = []
        for model in config.get_models():
            lines += entity(model)
        for model in config.get_models():
            lines += relations(model)
        parts += [f"\n## apps/{config.label}\n", diagram(lines)]
    return "\n".join(parts) + "\n"


def main() -> int:
    sys.path.insert(0, str(ROOT))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    import django

    django.setup()
    content = render()
    if "--check" in sys.argv[1:]:
        if TARGET.exists() and TARGET.read_text(encoding="utf-8") == content:
            print("docs/er.md está em dia.")
            return 0
        print("docs/er.md está desatualizado: rode `python scripts/generate_er.py`.")
        return 1
    TARGET.write_text(content, encoding="utf-8")
    print(f"Gravado: {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
