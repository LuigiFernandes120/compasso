"""A documentação acompanha o código (fase 20)."""

import re
from pathlib import Path

import pytest
from django.apps import apps
from django.conf import settings

from scripts import generate_er

ROOT = Path(settings.BASE_DIR)
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]


def test_er_diagram_is_up_to_date():
    current = (ROOT / "docs" / "er.md").read_text(encoding="utf-8")

    assert current == generate_er.render(), "rode `python scripts/generate_er.py`"


def test_data_model_document_names_every_model_and_field():
    text = (ROOT / "docs" / "modelo-de-dados.md").read_text(encoding="utf-8")
    described = dict(re.findall(r"^- \*\*(\w+)\*\*(.*)$", text, re.M))
    # Comuns a muitos modelos e explicados uma vez no começo do documento.
    common = {"id", "created_at", "updated_at", "deleted_at"}
    # Herdados do Django (`AbstractBaseUser`, `PermissionsMixin`), citados pela classe.
    common |= {"password", "last_login", "is_superuser", "groups", "user_permissions"}

    for config in generate_er.our_apps():
        for model in config.get_models():
            assert model.__name__ in described, model
            fields = {f.name for f in (*model._meta.local_fields, *model._meta.local_many_to_many)}
            for name in fields - common:
                assert re.search(rf"\b{name}\b", described[model.__name__]), (model, name)
    assert apps.ready


@pytest.mark.parametrize("path", DOCS, ids=lambda path: path.name)
def test_local_links_exist(path):
    for target in re.findall(r"\]\(([^)#\s]+)[^)]*\)", path.read_text(encoding="utf-8")):
        if "://" not in target:
            assert (path.parent / target).exists(), target
