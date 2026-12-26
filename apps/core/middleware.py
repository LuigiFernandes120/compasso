"""Middlewares do núcleo."""

from django.conf import settings
from django.http import HttpResponse
from django.template.defaultfilters import filesizeformat
from django.utils.translation import gettext as _

# Folga para os demais campos do formulário e os separadores do multipart. Um arquivo
# pouco acima do limite passa daqui e é recusado, com mensagem, na validação.
MULTIPART_OVERHEAD = 1024 * 1024


class UploadLimitMiddleware:
    """
    Recusa (413) requisições grandes demais **antes** de ler o corpo.

    Precisa ser um middleware, e não uma checagem na view: o `CsrfViewMiddleware` lê o
    formulário inteiro, arquivo incluído, antes de a view ser chamada.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            length = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            length = 0  # cabeçalho inválido: o próprio Django trata como corpo vazio
        if length > settings.MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD:
            limit = filesizeformat(settings.MAX_UPLOAD_BYTES)
            return HttpResponse(
                _("O arquivo passa do limite de %(limit)s.") % {"limit": limit},
                status=413,
                content_type="text/plain; charset=utf-8",
            )
        return self.get_response(request)


# Páginas abertas a visitantes e a buscadores (fase 18).
PUBLIC_PREFIXES = ("/a/", "/artistas-publicos/")


class RobotsMiddleware:
    """
    `X-Robots-Tag: noindex` em tudo, menos nas páginas públicas.

    É um cabeçalho, e não um robots.txt: este só pede para não visitar, e um endereço
    citado em outro site ainda poderia aparecer na busca.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith(PUBLIC_PREFIXES):
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response


# Tudo vem do próprio site (não há CDN). Scripts embutidos no HTML e `eval` ficam proibidos: um
# trecho injetado por alguém não executa. Os estilos embutidos continuam liberados porque o
# Chart.js e alguns templates usam o atributo `style`.
CONTENT_SECURITY_POLICY = "; ".join(
    (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",  # ícones do Bootstrap são SVGs dentro do CSS
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )
)


class ContentSecurityPolicyMiddleware:
    """`Content-Security-Policy` em todas as respostas (docs/seguranca.md)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # A página de erro do modo de desenvolvimento usa scripts embutidos.
        if not (settings.DEBUG and response.status_code >= 500):
            response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        return response
