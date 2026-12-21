"""
Assistente de primeiro acesso (D-037): funções → perfil artístico (opcional) → primeiros
passos. Fica no app de contas porque decide quando a conta está "pronta" para uso.

Enquanto `User.onboarding_completed` for falso, o `OnboardingMiddleware` leva a pessoa
para cá. A ordem é garantida só no passo 1: sem funções escolhidas, os demais passos
mandam de volta para ele.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.forms import post_data
from apps.core.navigation import reverse_or_none
from apps.profiles import services as profile_services
from apps.profiles.forms import FunctionsForm, OnboardingArtistForm

# Atalhos do passo 3: aparecem só quando a tela já existe (fases 04, 07 e 12).
FIRST_STEPS = [
    ("compositions:create", "music-note-beamed", _("Criar sua primeira composição")),
    ("projects:list", "people", _("Convidar alguém para colaborar")),
    ("streaming:import", "cloud-upload", _("Importar métricas de streaming")),
]


def _done(user):
    return redirect("core:home") if user.onboarding_completed else None


@login_required
def start(request):
    if request.user.onboarding_completed:
        return redirect("core:home")
    if not request.user.profile.functions:
        return redirect("onboarding:functions")
    return redirect("onboarding:artist")


@login_required
def functions(request):
    if response := _done(request.user):
        return response
    profile = request.user.profile
    form = FunctionsForm(**post_data(request), initial={"functions": profile.functions})
    if request.method == "POST" and form.is_valid():
        profile.functions = form.cleaned_data["functions"]
        profile.save(update_fields=["functions", "updated_at"])
        return redirect("onboarding:artist")
    return render(request, "accounts/onboarding/functions.html", {"form": form, "step": 1})


@login_required
def artist(request):
    if response := _done(request.user):
        return response
    if not request.user.profile.functions:
        return redirect("onboarding:functions")
    form = OnboardingArtistForm(**post_data(request))
    if request.method == "POST":
        if "skip" in request.POST:
            return redirect("onboarding:first_steps")
        if form.is_valid():
            profile_services.create_artist_profile(
                owner=request.user,
                stage_name=form.cleaned_data["stage_name"],
                genres=form.cleaned_data["genres"],
            )
            messages.success(request, _("Perfil artístico criado."))
            return redirect("onboarding:first_steps")
    return render(request, "accounts/onboarding/artist.html", {"form": form, "step": 2})


@login_required
def first_steps(request):
    if response := _done(request.user):
        return response
    if not request.user.profile.functions:
        return redirect("onboarding:functions")
    steps = [
        {"name": name, "url": reverse_or_none(name), "icon": icon, "label": label}
        for name, icon, label in FIRST_STEPS
    ]
    return render(request, "accounts/onboarding/first_steps.html", {"steps": steps, "step": 3})


@require_POST
@login_required
def finish(request):
    if not request.user.profile.functions:
        return redirect("onboarding:functions")
    profile_services.complete_onboarding(request.user)
    # Atalho escolhido no passo 3. Só nomes da lista FIRST_STEPS são aceitos: um `next`
    # livre permitiria redirecionar para qualquer endereço.
    shortcut = request.POST.get("next")
    if shortcut in {name for name, _icon, _label in FIRST_STEPS} and reverse_or_none(shortcut):
        return redirect(shortcut)
    # Quem entrou por um convite vai para o conteúdo compartilhado. O endereço vem da
    # sessão, gravado pelo servidor ao aceitar o convite.
    if destination := request.session.pop("after_onboarding", None):
        return redirect(destination)
    messages.success(request, _("Tudo pronto! Este é o seu painel."))
    return redirect("core:home")
