"""
Comparação entre dois snapshots e a renderização das diferenças da letra.

Sem acesso ao banco: recebe os dicionários de `snapshots.build_snapshot`. Todo texto
vindo das pessoas passa por `escape`/`format_html`; o único HTML gerado é o daqui.
"""

import re
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher

from django.utils.html import escape, format_html, format_html_join
from django.utils.safestring import SafeString, mark_safe
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.workflow.stages import Stage

from .models import Attachment, Composition, Credit, Language, LyricSection, MusicalKey

EMPTY = "—"

# Campo do snapshot → rótulo, na ordem de exibição.
FIELD_LABELS = {
    "title": gettext_lazy("Título"),
    "status": gettext_lazy("Status"),
    "current_stage": gettext_lazy("Etapa"),
    "genre": gettext_lazy("Gênero"),
    "tags": gettext_lazy("Tags"),
    "composed_on": gettext_lazy("Data de criação"),
    "key": gettext_lazy("Tom"),
    "bpm": gettext_lazy("BPM"),
    "language": gettext_lazy("Idioma"),
    "explicit": gettext_lazy("Letra explícita"),
    "isrc": gettext_lazy("ISRC"),
    "artist_profile_ids": gettext_lazy("Artistas"),
    "notes": gettext_lazy("Notas"),
    "references": gettext_lazy("Referências"),
}
_CHOICES = {
    "status": Composition.Status,
    "current_stage": Stage,
    "key": MusicalKey,
    "language": Language,
}


def _label(choices, value) -> str:
    # Um valor que deixou de existir no código aparece como foi gravado.
    return str(dict(choices.choices).get(value, value))


def display_value(snapshot: dict, field: str) -> str:
    """Valor de um metadado como aparece na tela."""
    value = snapshot["metadata"][field]
    labels = snapshot["labels"]
    if field == "explicit":
        return _("Sim") if value else _("Não")
    if value in ("", None, []):
        return EMPTY
    if field in _CHOICES:
        return _label(_CHOICES[field], value)
    if field == "genre":
        return labels["genre"]
    if field == "tags":
        return ", ".join(value)
    if field == "artist_profile_ids":
        return ", ".join(labels["artists"][str(pk)] for pk in value)
    if field == "composed_on":
        return date.fromisoformat(value).strftime("%d/%m/%Y")
    return str(value)


def metadata_rows(snapshot: dict) -> list[dict]:
    """Todos os metadados, para a tela de detalhe da versão."""
    return [
        {"label": label, "value": display_value(snapshot, field)}
        for field, label in FIELD_LABELS.items()
    ]


def metadata_changes(before: dict, after: dict) -> list[dict]:
    """Só os campos alterados. Compara os valores gravados, não o texto exibido."""
    return [
        {
            "label": label,
            "before": display_value(before, field),
            "after": display_value(after, field),
        }
        for field, label in FIELD_LABELS.items()
        if before["metadata"][field] != after["metadata"][field]
    ]


# --- Créditos e anexos -----------------------------------------------------------------


def credit_names(snapshot: dict) -> list[str]:
    names = snapshot["labels"]["participants"]
    return [
        f"{names[str(credit['participant_id'])]} ({_label(Credit.Role, credit['role'])})"
        for credit in snapshot["credits"]
    ]


def _credits_by_key(snapshot):
    keys = [(credit["participant_id"], credit["role"]) for credit in snapshot["credits"]]
    return dict(zip(keys, credit_names(snapshot), strict=True))


def credit_changes(before: dict, after: dict) -> dict:
    old, new = _credits_by_key(before), _credits_by_key(after)
    return {
        "added": [name for key, name in new.items() if key not in old],
        "removed": [name for key, name in old.items() if key not in new],
    }


def attachment_rows(snapshot: dict) -> list[dict]:
    return [
        {**item, "category_label": _label(Attachment.Category, item["category"])}
        for item in snapshot["attachments"]
    ]


def attachment_changes(before: dict, after: dict) -> dict:
    old = {item["attachment_id"]: item for item in attachment_rows(before)}
    new = {item["attachment_id"]: item for item in attachment_rows(after)}
    return {
        "added": [item for pk, item in new.items() if pk not in old],
        "removed": [item for pk, item in old.items() if pk not in new],
        "changed": [
            {**item, "before": old[pk]["version_number"], "after": item["version_number"]}
            for pk, item in new.items()
            if pk in old and old[pk]["version_number"] != item["version_number"]
        ],
    }


def changed_parts(before: dict, after: dict) -> list[str]:
    """Resumo para a lista de versões: ["BPM", "letra", "arquivos"]."""
    parts = [
        str(label)
        for field, label in FIELD_LABELS.items()
        if before["metadata"][field] != after["metadata"][field]
    ]
    for key, label in (
        ("sections", _("letra")),
        ("credits", _("créditos")),
        ("attachments", _("arquivos")),
    ):
        if before[key] != after[key]:
            parts.append(label)
    return parts


# --- Letra: alinhamento das seções -----------------------------------------------------


@dataclass(frozen=True)
class SectionDiff:
    status: str  # equal | changed | added | removed
    heading: str
    old_heading: str  # preenchido só se o título mudou
    moved: tuple[int, int] | None  # (posição antes, posição depois), a partir de 1
    html: SafeString


def section_heading(section: dict) -> str:
    return section["label"] or _label(LyricSection.Kind, section["kind"])


def _similarity(before: dict, after: dict) -> float:
    # quick_ratio conta palavras em comum em tempo linear; ratio() seria lento em textos
    # longos, e aqui só é preciso escolher o par mais parecido.
    words = before["text"].split(), after["text"].split()
    return SequenceMatcher(None, *words, autojunk=False).quick_ratio()


def _match_sections(before: list[dict], after: list[dict]) -> dict[int, int]:
    """
    Decide qual seção de `after` corresponde a cada uma de `before` ({antes: depois}).

    Os snapshots não guardam ids de seção (restaurar recria todas), então o par é deduzido
    da certeza maior para a menor:
    1. idênticas na mesma ordem relativa;  2. idênticas em qualquer ordem;
    3. mesmo tipo e rótulo;  4. mesmo tipo;  5. outro tipo, mas com texto parecido.
    Dentro de cada passo vence o texto mais parecido e, no empate, a posição mais próxima.
    """
    keys_before = [(s["kind"], s["label"], s["text"]) for s in before]
    keys_after = [(s["kind"], s["label"], s["text"]) for s in after]
    pairs = {}
    for block in SequenceMatcher(
        None, keys_before, keys_after, autojunk=False
    ).get_matching_blocks():
        pairs.update({block.a + n: block.b + n for n in range(block.size)})

    rules = [
        lambda i, j: keys_before[i] == keys_after[j],
        lambda i, j: keys_before[i][:2] == keys_after[j][:2],
        lambda i, j: keys_before[i][0] == keys_after[j][0],
        lambda i, j: _similarity(before[i], after[j]) >= 0.6,
    ]
    for rule in rules:
        free_before = [i for i in range(len(before)) if i not in pairs]
        free_after = set(range(len(after))) - set(pairs.values())
        candidates = sorted(
            (-_similarity(before[i], after[j]), abs(i - j), i, j)
            for i in free_before
            for j in free_after
            if rule(i, j)
        )
        for _score, _distance, i, j in candidates:
            if i not in pairs and j in free_after:
                pairs[i] = j
                free_after.discard(j)
    return pairs


def _in_order(values: list[int]) -> set[int]:
    """Maior subsequência crescente: o maior grupo de seções que manteve a ordem."""
    tails: list[int] = []  # menor último valor de uma subsequência de cada tamanho
    lengths = []
    for value in values:
        index = bisect_left(tails, value)
        tails[index : index + 1] = [value]
        lengths.append(index + 1)
    kept, wanted = set(), len(tails)
    for value, length in zip(reversed(values), reversed(lengths), strict=True):
        if length == wanted and (not kept or value < min(kept)):
            kept.add(value)
            wanted -= 1
    return kept


def section_diffs(before: list[dict], after: list[dict]) -> list[SectionDiff]:
    """
    Seções na ordem de `after`, com as removidas logo após a vizinha que as precedia.

    Só é "movida" a seção que trocou de ordem em relação às outras: inserir uma intro
    empurra todas uma posição, mas não move nenhuma.
    """
    pairs = _match_sections(before, after)
    origin = {j: i for i, j in pairs.items()}
    kept = _in_order([origin[j] for j in sorted(origin)])
    entries = []
    for j, section in enumerate(after):
        i = origin.get(j)
        old = before[i] if i is not None else None
        status = "added" if old is None else "equal" if old == section else "changed"
        heading = section_heading(section)
        renamed = old is not None and section_heading(old) != heading
        entries.append(
            (
                (j, 0, 0),
                SectionDiff(
                    status=status,
                    heading=heading,
                    old_heading=section_heading(old) if renamed else "",
                    moved=(i + 1, j + 1) if old is not None and i not in kept else None,
                    html=render_text_diff(old["text"] if old else "", section["text"]),
                ),
            )
        )
    previous = -1
    for i, section in enumerate(before):
        if i in pairs:
            previous = pairs[i]
            continue
        html = render_text_diff(section["text"], "")
        entries.append(
            ((previous, 1, i), SectionDiff("removed", section_heading(section), "", None, html))
        )
    return [entry for _key, entry in sorted(entries, key=lambda item: item[0])]


# --- Letra: linhas e palavras ----------------------------------------------------------


def _highlight_words(before: str, after: str) -> tuple[SafeString, SafeString]:
    """As duas linhas com as palavras diferentes marcadas."""
    # Palavras, espaços e pontuação separados: trocar uma vírgula não marca a palavra.
    old, new = (re.findall(r"\w+|\s+|[^\w\s]", line) for line in (before, after))
    left, right = [], []
    for tag, a1, a2, b1, b2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        removed, added = "".join(old[a1:a2]), "".join(new[b1:b2])
        if tag == "equal":
            left.append(escape(removed))
            right.append(escape(added))
            continue
        if removed:
            left.append(format_html('<del class="cp-diff-word">{}</del>', removed))
        if added:
            right.append(format_html('<ins class="cp-diff-word">{}</ins>', added))
    # Seguro: cada pedaço acima já passou por escape ou format_html.
    return mark_safe("".join(left)), mark_safe("".join(right))


def diff_lines(before: str, after: str) -> list[tuple[str, SafeString, SafeString]]:
    """Linhas alinhadas: (equal | changed | added | removed, esquerda, direita)."""
    old, new = before.splitlines(), after.splitlines()
    rows = []
    for tag, a1, a2, b1, b2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag == "equal":
            rows += [("equal", escape(line), escape(line)) for line in old[a1:a2]]
            continue
        # Num bloco trocado, a 1ª linha antiga fica ao lado da 1ª nova, e assim por
        # diante; o que sobra de um dos lados foi removido ou adicionado.
        paired = min(a2 - a1, b2 - b1)
        for n in range(paired):
            rows.append(("changed", *_highlight_words(old[a1 + n], new[b1 + n])))
        rows += [("removed", escape(line), escape("")) for line in old[a1 + paired : a2]]
        rows += [("added", escape(""), escape(line)) for line in new[b1 + paired : b2]]
    return rows


# Sinal ao lado de cada linha: a diferença não pode depender só da cor.
_SIGNS = {"equal": ("", ""), "changed": ("−", "+"), "removed": ("−", ""), "added": ("", "+")}


def render_text_diff(before: str, after: str) -> SafeString:
    """Linhas de uma tabela de duas colunas (antes, depois); vazio se não há texto."""
    return format_html_join(
        "\n",
        '<tr class="cp-diff-{}"><td class="cp-diff-sign">{}</td><td class="cp-diff-old">{}</td>'
        '<td class="cp-diff-sign">{}</td><td class="cp-diff-new">{}</td></tr>',
        (
            (kind, _SIGNS[kind][0], left, _SIGNS[kind][1], right)
            for kind, left, right in diff_lines(before, after)
        ),
    )


def compare(before: dict, after: dict) -> dict:
    """Tudo o que a tela de comparação mostra."""
    return {
        "metadata": metadata_changes(before, after),
        "credits": credit_changes(before, after),
        "attachments": attachment_changes(before, after),
        "sections": section_diffs(before["sections"], after["sections"]),
        "lyrics_changed": before["sections"] != after["sections"],
        "credits_changed": before["credits"] != after["credits"],
        "attachments_changed": before["attachments"] != after["attachments"],
    }
