"""
Entrega de imagens enviadas pelos usuários, sempre por view autenticada (D-072).

`MEDIA_ROOT` nunca é servido por URL pública (AGENTS.md §9). Cada app registra aqui os
tipos de imagem que possui, dizendo como achar o arquivo a partir de um id:

    media.register_image("avatar", lambda pk: Profile.objects.get(pk=pk).avatar)

e os templates apontam para `/midia/imagem/<tipo>/<id>/`. O `core` não importa os
outros apps: quem conhece o modelo é o app dono (ele registra no próprio `ready()`).
"""

import mimetypes
from collections.abc import Callable
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.http import FileResponse, Http404
from django.urls import reverse
from django.views.decorators.http import require_GET

_image_getters: dict[str, Callable[[int], object]] = {}
# Tipos com acesso restrito: usuário → objetos cuja imagem ele pode abrir.
_image_querysets: dict[str, Callable[[object], object]] = {}


def register_image(kind: str, getter: Callable[[int], object], *, queryset_for=None) -> None:
    """
    `getter(pk)` devolve o `FieldFile` da imagem ou lança `DoesNotExist`.

    Sem `queryset_for`, qualquer pessoa logada abre a imagem (avatares e fotos de
    artistas). Com ele, só quem encontra o objeto em `queryset_for(user)`.
    """
    _image_getters[kind] = getter
    if queryset_for:
        _image_querysets[kind] = queryset_for


def unregister_image(kind: str) -> None:
    _image_getters.pop(kind, None)
    _image_querysets.pop(kind, None)


def image_url(kind: str, pk: int, field_file) -> str:
    """
    URL da imagem com um "versionador" (`?v=`) baseado no nome do arquivo.

    Como cada upload ganha um nome novo (UUID), a URL muda quando a imagem muda, e o
    navegador pode guardar a imagem em cache sem nunca mostrar uma versão velha.
    """
    version = (field_file.name or "").rsplit("/", 1)[-1].split(".", 1)[0]
    return f"{reverse('core:image', kwargs={'kind': kind, 'pk': pk})}?v={version}"


@require_GET
@login_required
def image_view(request, kind, pk):
    """
    Devolve a imagem para usuários logados (a pública está em profiles/public_views.py).

    Tipo desconhecido, objeto inexistente (ou na lixeira) e objeto sem imagem dão 404.
    """
    getter = _image_getters.get(kind)
    if getter is None:
        raise Http404
    queryset_for = _image_querysets.get(kind)
    if queryset_for and not queryset_for(request.user).filter(pk=pk).exists():
        raise Http404
    try:
        field_file = getter(pk)
    except ObjectDoesNotExist as exc:
        raise Http404 from exc
    # private: só o navegador da pessoa guarda (nunca um proxy compartilhado).
    return image_response(field_file, cache_control="private, max-age=86400")


def image_response(field_file, *, cache_control: str, name: str = "") -> FileResponse:
    """
    Entrega o arquivo de um campo de imagem; vazio ou sumido do disco → 404.

    `name` troca o nome gravado no disco, que o Django mandaria em `Content-Disposition`.
    """
    if not field_file:
        raise Http404
    try:
        handle = field_file.open("rb")
    except FileNotFoundError as exc:
        raise Http404 from exc
    content_type = mimetypes.guess_type(field_file.name)[0] or "application/octet-stream"
    filename = f"{name}{Path(field_file.name).suffix}" if name else ""
    response = FileResponse(handle, content_type=content_type, filename=filename)
    response["Cache-Control"] = cache_control
    # Impede o navegador de "adivinhar" outro tipo e executar o conteúdo.
    response["X-Content-Type-Options"] = "nosniff"
    return response
