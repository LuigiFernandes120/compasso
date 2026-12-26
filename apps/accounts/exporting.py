"""
"Exportar meus dados" (D-078): um ZIP com JSON legível e, se a pessoa pedir, seus arquivos.

Entra o que é dela; dos outros, só o nome, quando a informação não faz sentido sem ele. Nunca
e-mails, comentários ou valores de terceiros. As consultas respeitam o que a pessoa ainda pode
ver: ter criado uma música não dá acesso a ela depois de sair.
"""

import json
import tempfile
import zipfile
from collections.abc import Iterator
from pathlib import Path

from django.core.serializers.json import DjangoJSONEncoder
from django.db.models import Q
from django.template.defaultfilters import filesizeformat
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _

from apps.compositions.models import AttachmentVersion, Composition
from apps.core.http import clean_file_name
from apps.finance.models import Expense
from apps.profiles.models import ArtistProfile
from apps.projects.models import Comment
from apps.projects.permissions import Role, role_q
from apps.projects.services import person_name
from apps.releases.models import Release
from apps.rights.selectors import distributions_of, shares_of
from apps.streaming.models import ImportBatch, MetricEntry
from apps.workflow.models import Task

MAX_FILES_BYTES = 500 * 1024 * 1024


class ExportError(Exception):
    """Exportação recusada; `str(exc)` é a mensagem para a tela."""


# --- O que entra -----------------------------------------------------------------------


def _artists(user):
    return ArtistProfile.objects.filter(memberships__user=user)


def _compositions(user):
    """Criadas por `user` e que ele ainda vê, ou que estão na lixeira dele."""
    return Composition.all_objects.filter(created_by=user).filter(
        Q(deleted_at__isnull=True) & role_q(user) | role_q(user, Role.OWNER)
    )


def _account(user) -> dict:
    profile = user.profile
    return {
        "email": user.email,
        "nome_completo": user.full_name,
        "cadastro": user.date_joined,
        "ultimo_acesso": user.last_login,
        "termos_aceitos_em": user.terms_accepted_at,
        "termos_versao": user.terms_version,
        "perfil": {
            "nome_de_exibicao": profile.display_name,
            "biografia": profile.bio,
            "funcoes": profile.get_functions_display(),
        },
    }


def _artist_profiles(user) -> list[dict]:
    found = _artists(user).prefetch_related(
        "genres", "platform_links__platform", "memberships__user__profile"
    )
    return [
        {
            "nome_artistico": artist.stage_name,
            "endereco": artist.slug,
            "biografia": artist.bio,
            "generos": [genre.name for genre in artist.genres.all()],
            "publico": artist.is_public,
            "links": {link.platform.name: link.url for link in artist.platform_links.all()},
            "membros": [
                {"nome": person_name(member.user), "papel": member.get_role_display()}
                for member in artist.memberships.all()
            ],
        }
        for artist in found
    ]


def _composition_data(composition) -> dict:
    return {
        "titulo": composition.title,
        "na_lixeira": composition.is_deleted,
        "situacao": composition.get_status_display(),
        "etapa": composition.get_current_stage_display(),
        "genero": composition.genre.name if composition.genre else "",
        "data_de_criacao": composition.composed_on,
        "tom": composition.get_key_display(),
        "bpm": composition.bpm,
        "idioma": composition.get_language_display(),
        "letra_explicita": composition.explicit,
        "isrc": composition.isrc,
        "notas": composition.notes,
        "referencias": composition.references,
        "tags": [tag.name for tag in composition.tags.all()],
        "artistas": [artist.stage_name for artist in composition.artist_profiles.all()],
        "letra": [
            {"secao": section.heading, "texto": section.text}
            for section in composition.lyric_sections.all()
        ],
        "creditos": [
            {"nome": credit.participant.name, "funcao": credit.get_role_display()}
            for credit in composition.credits.all()
        ],
        "versoes": [
            {
                "numero": version.number,
                "nota": version.note,
                "autor": person_name(version.author),
                "data": version.created_at,
                "letra": [
                    {"secao": item["label"] or item["kind"], "texto": item["text"]}
                    for item in version.snapshot.get("sections", [])
                ],
            }
            for version in composition.versions.all()
        ],
    }


def _composition_list(user) -> list[dict]:
    found = _compositions(user).select_related("genre").order_by("pk")
    return [
        _composition_data(composition)
        for composition in found.prefetch_related(
            "tags",
            "artist_profiles",
            "lyric_sections",
            "credits__participant",
            "versions__author__profile",
        )
    ]


def _tasks(user) -> list[dict]:
    found = Task.objects.visible_to(user).filter(assignee=user).select_related("composition")
    return [
        {
            "titulo": task.title,
            "descricao": task.description,
            "composicao": task.composition.title,
            "situacao": task.get_status_display(),
            "prioridade": task.get_priority_display(),
            "prazo": task.due_date,
            "concluida_em": task.completed_at,
        }
        for task in found.order_by("pk")
    ]


def _comments(user) -> list[dict]:
    # Sem o título do alvo: a pessoa pode ter perdido o acesso a ele.
    return [
        {
            "em": comment.get_target_type_display(),
            "texto": comment.body,
            "data": comment.created_at,
            "editado_em": comment.edited_at,
        }
        for comment in Comment.objects.filter(author=user)
    ]


def _releases(user) -> list[dict]:
    found = Release.objects.filter(artist_profile__in=_artists(user)).select_related(
        "artist_profile"
    )
    return [
        {
            "titulo": release.title,
            "artista": release.artist_profile.stage_name,
            "tipo": release.get_kind_display(),
            "situacao": release.get_status_display(),
            "data": release.release_date,
            "upc": release.upc,
            "distribuidora": release.distributor,
            "notas": release.notes,
            "faixas": [track.composition.title for track in release.tracks.all()],
            "links": {link.platform.name: link.url for link in release.platform_links.all()},
        }
        for release in found.prefetch_related(
            "tracks__composition", "platform_links__platform"
        ).order_by("pk")
    ]


def _metrics(user) -> list[dict]:
    found = MetricEntry.objects.filter(
        Q(artist_profile__in=_artists(user)) | Q(composition__in=_compositions(user))
    ).select_related("composition", "artist_profile", "platform")
    return [
        {
            "de": str(entry.target),
            "plataforma": entry.platform.name,
            "metrica": entry.get_metric_display(),
            "periodo": entry.get_granularity_display(),
            "inicio": entry.period_start,
            "valor": entry.value,
        }
        for entry in found
    ]


def _rights(user) -> dict:
    return {
        "participacoes": [
            {
                "composicao": share.split.composition.title,
                "tipo": share.split.get_kind_display(),
                "vale_a_partir_de": share.split.effective_from,
                "situacao": share.split.get_status_display(),
                "papel": share.get_role_display(),
                "percentual": share.percentage,
                "aceite": share.get_acceptance_display(),
            }
            for share in shares_of(user)
        ],
        "recebimentos": [
            {
                "composicao": part.entry.composition.title,
                "tipo": part.entry.get_revenue_type_display(),
                "periodo_inicio": part.entry.period_start,
                "periodo_fim": part.entry.period_end,
                "percentual": part.percentage,
                "valor": part.amount,
                "moeda": part.entry.currency,
                "valor_em_reais": part.amount_brl,
                "situacao": part.get_status_display(),
                "pago_em": part.paid_at,
            }
            for part in distributions_of(user)
        ],
    }


def _personal_expenses(user):
    return Expense.objects.filter(owner=user, scope=Expense.Scope.PERSONAL)


def _expenses(user) -> list[dict]:
    return [
        {
            "descricao": expense.description,
            "categoria": expense.get_category_display(),
            "valor": expense.amount,
            "data": expense.date,
            "pago_a": expense.paid_to.name if expense.paid_to else "",
        }
        for expense in _personal_expenses(user).select_related("paid_to")
    ]


def _notifications(user) -> list[dict]:
    return [
        {
            "tipo": item.get_kind_display(),
            "titulo": item.title,
            "texto": item.body,
            "data": item.created_at,
            "lida_em": item.read_at,
        }
        for item in user.notifications.all()
    ]


SECTIONS = {
    "conta.json": _account,
    "perfis_artisticos.json": _artist_profiles,
    "composicoes.json": _composition_list,
    "tarefas.json": _tasks,
    "comentarios.json": _comments,
    "lancamentos.json": _releases,
    "metricas.json": _metrics,
    "direitos.json": _rights,
    "despesas_pessoais.json": _expenses,
    "notificacoes.json": _notifications,
}


# --- Arquivos --------------------------------------------------------------------------


def _user_files(user) -> Iterator[tuple[str, object]]:
    """`(pasta e nome no ZIP, arquivo)` do que a pessoa enviou e ainda pode abrir."""
    if user.profile.avatar:
        yield "perfil", user.profile.avatar
    owned = ArtistProfile.objects.filter(memberships__user=user, memberships__role="owner")
    for artist in owned:
        if artist.photo:
            yield f"artistas/{artist.slug}", artist.photo
    versions = AttachmentVersion.objects.filter(
        uploaded_by=user,
        attachment__deleted_at__isnull=True,
        attachment__composition__in=Composition.objects.visible_to(user),
    )
    for version in versions.select_related("attachment__composition"):
        song = version.attachment.composition
        folder = f"composicoes/{song.pk}-{slugify(song.title)[:60]}"
        yield f"{folder}/{version.pk}-{clean_file_name(version.original_name)}", version.file
    for expense in _personal_expenses(user).exclude(receipt=""):
        yield f"comprovantes/{expense.pk}-{clean_file_name(expense.receipt_name)}", expense.receipt
    for batch in ImportBatch.objects.filter(user=user):
        yield f"importacoes/{batch.pk}-{clean_file_name(batch.original_name)}", batch.file


def _existing_files(user) -> list[tuple[str, Path, int]]:
    found = []
    for name, field_file in _user_files(user):
        path = Path(field_file.path)
        if not path.is_file():
            continue  # sumiu do disco: o resto da exportação ainda vale
        # Fotos não têm nome original: ganham a extensão do arquivo guardado.
        name = name if Path(name).suffix else f"{name}{path.suffix}"
        found.append((f"arquivos/{name}", path, path.stat().st_size))
    return found


def build_archive(user, *, include_files: bool = False):
    """
    ZIP pronto para leitura, num arquivo temporário que o sistema apaga ao ser fechado (o
    `FileResponse` faz isso ao terminar o envio, ou se a pessoa cancelar).
    """
    files = _existing_files(user) if include_files else []
    size = sum(size for _name, _path, size in files)
    if size > MAX_FILES_BYTES:
        raise ExportError(
            _(
                "Seus arquivos somam %(size)s, e o limite é %(limit)s. Exporte sem os arquivos e "
                "baixe-os pela aba Arquivos de cada composição."
            )
            % {"size": filesizeformat(size), "limit": filesizeformat(MAX_FILES_BYTES)}
        )

    # Sem `with`: quem fecha é o `FileResponse`, depois de enviar.
    output = tempfile.TemporaryFile(prefix="compasso-export-")  # noqa: SIM115
    try:
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, build in SECTIONS.items():
                content = json.dumps(
                    build(user), cls=DjangoJSONEncoder, ensure_ascii=False, indent=2
                )
                archive.writestr(name, content)
            for name, path, _size in files:
                # Sem comprimir: áudio e imagem já são comprimidos.
                archive.write(path, name, compress_type=zipfile.ZIP_STORED)
    except BaseException:
        output.close()
        raise
    output.seek(0)
    return output


def archive_name() -> str:
    return f"compasso-meus-dados-{timezone.localdate():%Y-%m-%d}.zip"
