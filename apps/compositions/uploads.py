"""
Validação dos arquivos anexados (D-024), sem tocar no banco nem no disco.

Extensão, assinatura (primeiros bytes) e categoria precisam concordar. A extensão sozinha
não prova nada: basta renomear um arquivo.
"""

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.template.defaultfilters import filesizeformat
from django.utils.translation import gettext_lazy as _
from PIL import Image

from apps.core.images import MAX_PIXELS

from .models import Attachment

HEADER_SIZE = 12
IMAGE_TYPES = frozenset({"png", "jpeg", "webp"})

# Extensão → tipo de conteúdo esperado.
EXTENSIONS = {
    ".mp3": "mp3",
    ".wav": "wav",
    ".pdf": "pdf",
    ".png": "png",
    ".jpg": "jpeg",
    ".jpeg": "jpeg",
    ".webp": "webp",
    ".zip": "zip",
}
MIME_TYPES = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "pdf": "application/pdf",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "zip": "application/zip",
}
MAX_RECEIPT_BYTES = 10 * 1024 * 1024
RECEIPT_TYPES = frozenset({"pdf", "png", "jpeg"})
RECEIPT_ACCEPT = ".pdf,.png,.jpg,.jpeg"
_AUDIO = frozenset({"mp3", "wav"})
CATEGORY_TYPES = {
    Attachment.Category.DEMO: _AUDIO,
    Attachment.Category.INSTRUMENTAL: _AUDIO,
    Attachment.Category.STEM: _AUDIO,
    Attachment.Category.MASTER: _AUDIO,
    Attachment.Category.COVER: IMAGE_TYPES,
    Attachment.Category.DOCUMENT: frozenset({"pdf"}),
    Attachment.Category.DAW_PROJECT: frozenset({"zip"}),
}


@dataclass(frozen=True)
class UploadInfo:
    extension: str
    mime: str


def detect_type(header: bytes) -> str | None:
    """Tipo de conteúdo pelos primeiros bytes do arquivo, ou `None` se for desconhecido."""
    if header.startswith(b"%PDF-"):
        return "pdf"
    if header.startswith(b"\x89PNG"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if header.startswith(b"PK\x03\x04"):
        return "zip"
    if header.startswith(b"RIFF"):
        return {b"WAVE": "wav", b"WEBP": "webp"}.get(header[8:12])
    if header.startswith(b"ID3") or _is_mp3_frame(header):
        return "mp3"
    return None


def _is_mp3_frame(header: bytes) -> bool:
    """
    Início de frame MPEG sem etiqueta ID3: 11 bits ligados e o campo "layer" = III (01).

    Conferir também o layer evita aceitar texto em UTF-16, que começa com FF FE e teria os
    mesmos 11 bits ligados.
    """
    return (
        len(header) >= 2
        and header[0] == 0xFF
        and header[1] & 0xE0 == 0xE0
        and header[1] & 0x06 == 0x02
    )


def extensions_for(category: str) -> list[str]:
    allowed = CATEGORY_TYPES[category]
    return [extension for extension, kind in EXTENSIONS.items() if kind in allowed]


def validate_upload(file, category: str) -> UploadInfo:
    """
    Confere tamanho, extensão, categoria, assinatura e, em imagens, se ela abre.

    As checagens vão da mais barata para a mais cara. Lança `ValidationError` com a
    mensagem para a tela; o arquivo volta para o início, pronto para ser gravado.
    """
    _check_size(file, settings.MAX_UPLOAD_BYTES)
    extension = Path(file.name or "").suffix.lower()
    kind = EXTENSIONS.get(extension)
    if kind is None:
        raise ValidationError(
            _("Tipo de arquivo não aceito. Envie MP3, WAV, PDF, PNG, JPG, WebP ou ZIP."),
            code="invalid_extension",
        )
    if kind not in CATEGORY_TYPES[category]:
        raise ValidationError(
            _("A categoria “%(category)s” aceita: %(extensions)s."),
            code="wrong_category",
            params={
                "category": Attachment.Category(category).label,
                "extensions": ", ".join(extensions_for(category)),
            },
        )
    return _check_content(file, kind, extension)


def validate_receipt(file) -> UploadInfo:
    """Comprovante de pagamento: PDF, PNG ou JPG de até 10 MB, com as mesmas checagens."""
    _check_size(file, MAX_RECEIPT_BYTES)
    extension = Path(file.name or "").suffix.lower()
    kind = EXTENSIONS.get(extension)
    if kind not in RECEIPT_TYPES:
        raise ValidationError(
            _("O comprovante precisa ser PDF, PNG ou JPG."), code="invalid_extension"
        )
    return _check_content(file, kind, extension)


def _check_size(file, maximum: int) -> None:
    if file.size > maximum:
        raise ValidationError(
            _("O arquivo tem %(size)s; o limite é %(max)s."),
            code="too_large",
            params={"size": filesizeformat(file.size), "max": filesizeformat(maximum)},
        )


def _check_content(file, kind: str, extension: str) -> UploadInfo:
    file.seek(0)
    detected = detect_type(file.read(HEADER_SIZE))
    file.seek(0)
    if detected != kind:
        raise ValidationError(
            _("O conteúdo do arquivo não corresponde à extensão %(extension)s."),
            code="mismatch",
            params={"extension": extension},
        )
    if kind in IMAGE_TYPES:
        _check_image(file)
        file.seek(0)
    return UploadInfo(extension=extension, mime=MIME_TYPES[kind])


def _check_image(file) -> None:
    try:
        # Sem `with`: fechar a imagem fecharia também o arquivo que ainda será gravado.
        image = Image.open(file)
        too_big = image.width * image.height > MAX_PIXELS
        if not too_big:
            image.load()  # decodifica os pixels: pega arquivo cortado ou corrompido
    except Exception as exc:
        # Um arquivo corrompido pode fazer o Pillow lançar quase qualquer exceção
        # (OSError, SyntaxError, ValueError, struct.error...).
        raise ValidationError(
            _("A imagem está corrompida e não pôde ser aberta."), code="invalid_image"
        ) from exc
    if too_big:
        raise ValidationError(_("A imagem tem dimensões grandes demais."), code="too_many_pixels")
