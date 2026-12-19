"""Respostas HTTP que funcionam tanto em requisições comuns quanto em HTMX."""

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
