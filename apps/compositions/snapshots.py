"""
Retrato (snapshot) de uma composição num dado momento, em JSON (D-025).

O conteúdo comparável é separado dos **rótulos** (`labels`): nomes de gênero, artistas e
participantes são guardados só para exibição. Assim, corrigir o nome de um participante
não faz a composição parecer alterada, e uma versão antiga continua legível mesmo que o
participante tenha sido apagado.
"""

from .models import Composition

# Campos copiados como estão. Os que exigem conversão são tratados em `build_snapshot`.
PLAIN_FIELDS = ("title", "status", "key", "bpm", "language", "explicit", "isrc", "current_stage")
TEXT_FIELDS = ("notes", "references")


def _text(value: str) -> str:
    # O navegador envia quebras de linha como \r\n; sem unificar, salvar o mesmo texto por
    # outro caminho pareceria uma mudança.
    return value.replace("\r\n", "\n")


def build_snapshot(composition: Composition) -> dict:
    """
    Estado atual da composição. Só lê o banco e é determinística: o mesmo conteúdo gera
    sempre o mesmo resultado, com as listas sem ordem própria (tags, créditos, artistas)
    ordenadas.

    Os anexos entram como **referência** (id e número da versão): o arquivo não é copiado,
    porque cada versão de anexo já é imutável.
    """
    credits = list(
        composition.credits.select_related("participant").order_by("participant_id", "role")
    )
    artists = list(composition.artist_profiles.order_by("pk"))
    attachments = composition.attachments.prefetch_related("versions").order_by("pk")
    return {
        "metadata": {
            **{name: getattr(composition, name) for name in PLAIN_FIELDS},
            **{name: _text(getattr(composition, name)) for name in TEXT_FIELDS},
            "genre": composition.genre_id,
            "composed_on": composition.composed_on.isoformat(),
            "tags": sorted(tag.name for tag in composition.tags.all()),
            "artist_profile_ids": [artist.pk for artist in artists],
        },
        "credits": [
            {"participant_id": credit.participant_id, "role": credit.role} for credit in credits
        ],
        "sections": [
            {"kind": section.kind, "label": section.label, "text": _text(section.text)}
            for section in composition.lyric_sections.order_by("position")
        ],
        "attachments": [
            {
                "attachment_id": attachment.pk,
                "title": attachment.title,
                "category": attachment.category,
                "version_number": attachment.current_version.number,
            }
            for attachment in attachments
        ],
        "labels": {
            "genre": composition.genre.name if composition.genre else "",
            # Chaves em texto: é como o JSON as devolve ao ler do banco.
            "artists": {str(artist.pk): artist.stage_name for artist in artists},
            "participants": {
                str(credit.participant_id): credit.participant.name for credit in credits
            },
        },
    }


def same_content(before: dict, after: dict) -> bool:
    """Compara tudo, menos os rótulos de exibição."""
    keys = ("metadata", "credits", "sections", "attachments")
    return all(before[key] == after[key] for key in keys)
