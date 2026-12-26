"""
Páginas e imagens abertas a visitantes (D-014).

Elas saem com `Cache-Control: public`, então a mesma resposta pode ser entregue a várias
pessoas. Por isso não dependem de quem pede: os templates são renderizados **sem a
requisição**, o que deixa de fora usuário, mensagens e token CSRF, e a sessão nem é aberta
(nada de `Set-Cookie`).
"""

from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_safe

from apps.core.media import image_response
from apps.core.pagination import paginate
from apps.core.search import icontains_unaccent

from .selectors import public_artists, public_page, public_releases

# Curto: quem desliga um bloco ou despublica espera que o visitante perceba logo.
CACHE_CONTROL = "public, max-age=300"
DIRECTORY_PAGE = 24


def _render(template: str, context: dict) -> HttpResponse:
    response = HttpResponse(render_to_string(template, context))
    response["Cache-Control"] = CACHE_CONTROL
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_safe
def page(request, slug):
    """Inexistente, na lixeira, privado e ocultado respondem o mesmo 404."""
    artist = get_object_or_404(public_artists(), slug=slug)
    content = public_page(artist)
    photo_url = reverse("profiles:public_photo", args=[slug])
    for release in content["releases"]:
        release["cover_url"] = reverse("profiles:public_cover", args=[slug, release["pk"]])
    context = {
        "page": content,
        "photo_url": photo_url,
        # O Open Graph exige endereços completos.
        "page_url": request.build_absolute_uri(request.path),
        "image_url": request.build_absolute_uri(photo_url) if content["has_photo"] else "",
    }
    return _render("profiles/public_page.html", context)


@require_safe
def directory(request):
    term = request.GET.get("q", "").replace("\0", "").strip()[:100]
    artists = icontains_unaccent(public_artists(), "stage_name", term)
    page_obj = paginate(
        request,
        artists.prefetch_related("genres").order_by("stage_name", "pk"),
        per_page=DIRECTORY_PAGE,
    )
    page_obj.object_list = [
        {
            "name": artist.stage_name,
            "url": reverse("profiles:public_page", args=[artist.slug]),
            "photo_url": (
                reverse("profiles:public_photo", args=[artist.slug])
                if artist.show_photo and artist.photo
                else ""
            ),
            "genres": [genre.name for genre in artist.genres.all()] if artist.show_genres else [],
        }
        for artist in page_obj.object_list
    ]
    # `request` só para a paginação manter a busca na URL; nada aqui consulta o usuário.
    return _render(
        "profiles/public_directory.html", {"page_obj": page_obj, "q": term, "request": request}
    )


# --- Imagens ---------------------------------------------------------------------------


@require_safe
def photo(request, slug):
    artist = get_object_or_404(public_artists(), slug=slug, show_photo=True)
    return image_response(artist.photo, cache_control=CACHE_CONTROL, name="foto")


@require_safe
def cover(request, slug, release_pk):
    artist = get_object_or_404(public_artists(), slug=slug, show_discography=True)
    release = public_releases(artist).filter(pk=release_pk).first()
    if release is None:
        raise Http404
    return image_response(release.cover, cache_control=CACHE_CONTROL, name="capa")
