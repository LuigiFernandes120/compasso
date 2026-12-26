"""Entrega de comprovantes (pagamentos e despesas). Quem pode abrir é decidido por quem chama."""

import logging
from pathlib import Path

from django.http import Http404
from django.utils.http import content_disposition_header

from apps.compositions.uploads import EXTENSIONS, MIME_TYPES
from apps.core.http import ranged_file_response

logger = logging.getLogger(__name__)


def receipt_response(request, field_file, original_name: str):
    mime = MIME_TYPES[EXTENSIONS[Path(field_file.name).suffix]]
    try:
        response = ranged_file_response(request, field_file.path, mime)
    except FileNotFoundError as exc:
        logger.error("Comprovante %s não está no disco.", field_file.name)
        raise Http404 from exc
    response["Content-Disposition"] = content_disposition_header(False, original_name)
    # Mesmos cuidados dos anexos (compositions.views.attachment_file).
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-cache"
    return response
