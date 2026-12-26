"""
Validação e preparo de imagens enviadas (avatar, foto de perfil artístico, capas).

Regras (fase 03, AGENTS.md §4):
- extensão **e** conteúdo precisam ser JPG, PNG ou WebP: um `.exe` renomeado para `.jpg`
  é recusado porque o Pillow não o reconhece como imagem;
- tamanho máximo de 2 MB;
- a imagem é **redesenhada** (não apenas copiada): reduzida para no máximo 512 px no
  lado maior e gravada sem metadados (EXIF com GPS, modelo da câmera etc.). Regravar
  também descarta qualquer conteúdo escondido depois dos dados da imagem.
"""

import io
import uuid
from pathlib import Path

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.template.defaultfilters import filesizeformat
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_SIDE = 512
# Teto de pixels antes de decodificar: protege contra "bombas de descompressão"
# (arquivo pequeno que vira uma imagem gigantesca na memória).
MAX_PIXELS = 40_000_000

# Formato detectado pelo Pillow → extensões aceitas e extensão gravada.
FORMATS = {
    "JPEG": ({".jpg", ".jpeg"}, ".jpg"),
    "PNG": ({".png"}, ".png"),
    "WEBP": ({".webp"}, ".webp"),
}
# O Pillow recusa sozinho as imagens muito acima do teto, com um erro que não é `OSError`.
IMAGE_ERRORS = (
    UnidentifiedImageError,
    Image.DecompressionBombError,
    OSError,
    SyntaxError,
    ValueError,
)
ALLOWED_EXTENSIONS = sorted(ext for exts, _ext in FORMATS.values() for ext in exts)


def process_image(upload, *, max_bytes=MAX_UPLOAD_BYTES, max_side=MAX_SIDE) -> ContentFile:
    """
    Valida `upload` e devolve uma imagem nova, reduzida e sem metadados.

    Lança `ValidationError` com mensagem em pt-BR para a interface. O nome do arquivo
    devolvido é um UUID: o nome original pode conter dados pessoais ou caracteres
    problemáticos e nunca é usado no disco.
    """
    extension = Path(upload.name or "").suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValidationError(_("Envie uma imagem JPG, PNG ou WebP."), code="invalid_extension")
    if upload.size > max_bytes:
        raise ValidationError(
            _("A imagem tem %(size)s; o máximo é %(max)s.")
            % {"size": filesizeformat(upload.size), "max": filesizeformat(max_bytes)},
            code="too_large",
        )

    upload.seek(0)
    try:
        # `formats`: os outros leitores do Pillow (TIFF, PSD...) nem chegam a ver o arquivo.
        with Image.open(upload, formats=list(FORMATS)) as probe:
            detected = probe.format
            width, height = probe.size
            # verify() confere a estrutura do arquivo sem decodificar os pixels.
            probe.verify()
    except IMAGE_ERRORS as exc:
        raise ValidationError(
            _("O arquivo não é uma imagem válida."), code="invalid_image"
        ) from exc

    if detected not in FORMATS or extension not in FORMATS[detected][0]:
        # Conteúdo de um tipo com extensão de outro (ex.: PNG chamado de .jpg) também
        # é recusado: extensão e assinatura precisam concordar.
        raise ValidationError(
            _("A extensão do arquivo não corresponde ao conteúdo da imagem."),
            code="mismatch",
        )
    if width * height > MAX_PIXELS:
        raise ValidationError(_("A imagem tem dimensões grandes demais."), code="too_many_pixels")

    # verify() deixa o objeto inutilizável: é preciso abrir de novo para ler os pixels.
    upload.seek(0)
    with Image.open(upload, formats=list(FORMATS)) as original:
        # Aplica a rotação indicada no EXIF antes de descartá-lo, senão fotos de celular
        # ficariam de lado.
        image = ImageOps.exif_transpose(original)
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        if detected == "JPEG":
            if image.mode not in ("RGB", "L"):
                image = image.convert("RGB")
            image.save(output, format="JPEG", quality=88, optimize=True)
        elif detected == "PNG":
            image.save(output, format="PNG", optimize=True)
        else:
            image.save(output, format="WEBP", quality=88)
        # Nenhum `exif=`/`pnginfo=` é passado ao salvar: o arquivo novo sai sem metadados.

    return ContentFile(output.getvalue(), name=f"{uuid.uuid4().hex}{FORMATS[detected][1]}")


class ProcessedImageField(forms.FileField):
    """
    Campo de formulário que entrega a imagem já validada e processada.

    Aceita o "remover" do `ClearableFileInput` (devolve `False`, e o Django limpa o
    campo do modelo) e mantém a imagem atual quando nada é enviado.
    """

    widget = forms.ClearableFileInput

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            "help_text", _("JPG, PNG ou WebP, até 2 MB. A imagem é reduzida para 512 px.")
        )
        super().__init__(*args, **kwargs)
        self.widget.attrs.setdefault("accept", ",".join(ALLOWED_EXTENSIONS))

    def clean(self, data, initial=None):
        value = super().clean(data, initial)
        if isinstance(value, UploadedFile):
            return process_image(value)
        return value


def delete_replaced_file(old_name: str, field_file) -> None:
    """
    Apaga do disco o arquivo antigo quando a imagem foi trocada ou removida.

    Chamado depois de salvar o modelo. Não fazemos isso com sinais para manter o fluxo
    explícito nos serviços/formulários que trocam a imagem.
    """
    if old_name and old_name != (field_file.name or ""):
        field_file.storage.delete(old_name)
