"""
Confere static/vendor/VERSIONS.md: cada arquivo listado existe e tem o hash registrado,
e nenhum arquivo do vendor ficou fora da lista (critério de verificação da fase 01).
"""

import hashlib
import re

from django.conf import settings

VENDOR = settings.BASE_DIR / "static" / "vendor"
ROW = re.compile(r"^\| `(?P<path>[^`]+)` \| `(?P<sha>[0-9a-f]{64})` \|$")


def _listed():
    text = (VENDOR / "VERSIONS.md").read_text(encoding="utf-8")
    return {m["path"]: m["sha"] for line in text.splitlines() if (m := ROW.match(line))}


def test_every_listed_file_matches_its_sha256():
    listed = _listed()

    assert listed, "VERSIONS.md sem tabela de hashes"
    for path, sha in listed.items():
        digest = hashlib.sha256((VENDOR / path).read_bytes()).hexdigest()
        assert digest == sha, f"{path} foi alterado ou corrompido"


def test_every_vendor_file_is_listed():
    on_disk = {
        p.relative_to(VENDOR).as_posix()
        for p in VENDOR.rglob("*")
        if p.is_file() and p.name != "VERSIONS.md"
    }

    assert on_disk == set(_listed())


def test_required_libraries_are_present():
    listed = _listed()

    for required in [
        "bootstrap/bootstrap.min.css",
        "bootstrap/bootstrap.bundle.min.js",
        "bootstrap-icons/bootstrap-icons.min.css",
        "bootstrap-icons/fonts/bootstrap-icons.woff2",
        "htmx/htmx.min.js",
        "chartjs/chart.umd.min.js",
        "sortablejs/Sortable.min.js",
    ]:
        assert required in listed
