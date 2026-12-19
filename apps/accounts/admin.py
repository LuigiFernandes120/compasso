from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import UserChangeForm as DjangoUserChangeForm
from django.contrib.auth.forms import UserCreationForm as DjangoUserCreationForm
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .models import User


class UserCreationForm(DjangoUserCreationForm):
    """Formulário de criação do Admin usando e-mail no lugar de username."""

    class Meta:
        model = User
        fields = ("email", "full_name")
        field_classes = {"email": forms.EmailField}


class UserChangeForm(DjangoUserChangeForm):
    class Meta:
        model = User
        fields = "__all__"
        field_classes = {"email": forms.EmailField}


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    # O UserAdmin do Django presume o campo `username`; aqui tudo gira em torno do e-mail.
    form = UserChangeForm
    add_form = UserCreationForm

    list_display = ("email", "full_name", "is_staff", "is_active", "date_joined", "last_login")
    list_filter = ("is_staff", "is_superuser", "is_active", "onboarding_completed")
    search_fields = ("email", "full_name")
    ordering = ("email",)
    readonly_fields = ("last_login", "date_joined")
    actions = ["deactivate_users"]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Dados pessoais"), {"fields": ("full_name", "onboarding_completed")}),
        (
            _("Permissões"),
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        (_("Datas importantes"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "full_name", "password1", "password2"),
            },
        ),
    )

    @admin.action(description=_("Desativar usuários selecionados"))
    def deactivate_users(self, request, queryset):
        """
        Desativa em vez de excluir: usuários nunca são apagados (ver models.py).

        A própria conta de quem executa a ação é ignorada, para o administrador não
        se trancar fora do Admin por engano.
        """
        count = queryset.filter(is_active=True).exclude(pk=request.user.pk).update(is_active=False)
        self.message_user(
            request,
            ngettext(
                "%(count)d usuário desativado.",
                "%(count)d usuários desativados.",
                count,
            )
            % {"count": count},
            messages.SUCCESS,
        )
