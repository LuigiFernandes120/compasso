"""Respostas HTTP reutilizáveis: redirecionamento com HTMX e entrega de arquivos."""

import re
from pathlib import Path

from django.http import HttpResponse, StreamingHttpResponse
from django.shortcuts import redirect, resolve_url
from django_htmx.http import HttpResponseClientRedirect


def htmx_redirect(request, to, *args, **kwargs):
    """
    Redireciona para `to` (URL, nome de rota ou objeto com `get_absolute_url`).

    Numa requisição HTMX, um 302 comum seria seguido pelo próprio HTMX e a página nova
    seria encaixada dentro do alvo do fragmento. Por isso, nesse caso, respondemos com o
    cabeçalho `HX-Redirect`, que faz o navegador carregar a página inteira.
    """
    if getattr(request, "htmx", False):
        return HttpResponseClientRedirect(resolve_url(to, *args, **kwargs))
    return redirect(to, *args, **kwargs)


def clean_file_name(name: str) -> str:
    """Só o nome, sem pastas nem caracteres de controle, preservando a extensão."""
    name = "".join(char for char in name.replace("\\", "/").split("/")[-1] if char.isprintable())
    path = Path(name)
    return f"{path.stem[: 255 - len(path.suffix)]}{path.suffix}"


# --- Arquivos com suporte a Range ------------------------------------------------------

BLOCK_SIZE = 64 * 1024
# Até 19 dígitos cobrem qualquer tamanho de arquivo e evitam converter números absurdos.
_RANGE = re.compile(r"bytes=([0-9]{0,19})-([0-9]{0,19})")


class FileSlice:
    """
    Lê `length` bytes a partir de `start`, em blocos, sem carregar o arquivo na memória.

    É uma classe, e não um gerador, por causa do `close()`: o Django o chama ao fim da
    resposta, e um gerador que nem começou a rodar não fecharia o arquivo.
    """

    def __init__(self, path, start: int, length: int):
        # Sem `with`: quem fecha é o `close()`, quando a resposta termina.
        self._file = Path(path).open("rb")  # noqa: SIM115
        self._file.seek(start)
        self._remaining = length

    def __iter__(self):
        return self

    def __next__(self) -> bytes:
        block = self._file.read(min(BLOCK_SIZE, self._remaining))
        if not block:
            raise StopIteration
        self._remaining -= len(block)
        return block

    def close(self):
        self._file.close()


def _parse_range(header: str, size: int) -> tuple[int, int] | None:
    """
    (início, fim) inclusivos, ou `None` para "mande o arquivo inteiro".

    Lança `ValueError` se o intervalo não puder ser atendido (vira 416). Outra unidade ou
    vários intervalos são ignorados: a norma permite, e nenhum player precisa deles.
    """
    header = header.strip()
    if not header.startswith("bytes=") or "," in header:
        return None
    match = _RANGE.fullmatch(header)
    if match is None:
        raise ValueError("Range malformado")
    first, last = match.groups()
    if not first:  # bytes=-n: os últimos n bytes
        suffix = int(last or 0)
        start, end = max(size - suffix, 0), size - 1
        if suffix == 0:
            raise ValueError("Range vazio")
    else:
        start = int(first)
        # Fim ausente ou além do arquivo: vai até o último byte.
        end = min(int(last), size - 1) if last else size - 1
    if start > end:
        raise ValueError("Range fora do arquivo")
    return start, end


def ranged_file_response(request, path, content_type: str) -> HttpResponse:
    """
    Entrega um arquivo do disco aceitando `Range`: é o que permite ao player de áudio
    avançar a barra de tempo sem baixar tudo antes.

    200 sem `Range`, 206 com um intervalo válido, 416 se ele não puder ser atendido.
    """
    size = Path(path).stat().st_size
    try:
        requested = _parse_range(request.headers.get("Range", ""), size)
    except ValueError:
        return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
    start, end = requested or (0, size - 1)
    length = end - start + 1
    response = StreamingHttpResponse(
        FileSlice(path, start, length),
        status=206 if requested else 200,
        content_type=content_type,
        headers={"Accept-Ranges": "bytes", "Content-Length": str(length)},
    )
    if requested:
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response
