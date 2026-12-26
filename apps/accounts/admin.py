"""
Admin de usuários (D-010): consultar, desativar e reativar.

O cadastro é feito pela própria pessoa, que aceita os termos, e a senha nunca passa por aqui:
a equipe só envia o link de redefinição. Os acessos (equipe, grupos, permissões) são só de
superusuário; se a equipe os mudasse, qualquer um dela poderia se promover.
"""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import PasswordResetForm
from django.core.exceptions import PermissionDenied
from django.forms import ModelForm
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from apps.profiles.models import Function

from .models import User

ACCESS_FIELDS = ("is_staff", "is_superuser", "groups", "user_permissions")


class FunctionFilter(admin.SimpleListFilter):
    title = _("função")
    parameter_name = "function"

    def lookups(self, request, model_admin):
        return Function.choices

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(profile__functions__contains=[self.value()])
        return queryset


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    # O UserAdmin do Django presume o campo `username`; aqui tudo gira em torno do e-mail. O
    # formulário simples deixa de fora o campo de senha do `UserChangeForm`.
    form = ModelForm

    list_display = ("email", "full_name", "is_staff", "is_active", "date_joined", "last_login")
    list_filter = ("is_active", "is_staff", "is_superuser", "date_joined", FunctionFilter)
    search_fields = ("email", "full_name")
    ordering = ("email",)
    actions = ["deactivate_users", "reactivate_users", "send_password_reset"]

    fieldsets = (
        (None, {"fields": ("email", "full_name", "is_active")}),
        (_("Permissões"), {"fields": ACCESS_FIELDS}),
        (
            _("Datas importantes"),
            {"fields": ("last_login", "date_joined", "terms_accepted_at", "terms_version")},
        ),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        # Um registro anônimo não volta a ser conta, e a equipe não mexe em superusuários.
        if obj and (obj.is_removed or (obj.is_superuser and not request.user.is_superuser)):
            return False
        return super().has_change_permission(request, obj)

    def get_readonly_fields(self, request, obj=None):
        editable = {"is_active", *(ACCESS_FIELDS if request.user.is_superuser else ())}
        if obj == request.user:
            editable = set()  # ninguém se tranca fora do Admin por engano
        fields = [name for _title, options in self.fieldsets for name in options["fields"]]
        return [name for name in fields if name not in editable]

    def user_change_password(self, request, id, form_url=""):
        raise PermissionDenied

    def _editable(self, request, queryset):
        """O que as ações podem mudar: as mesmas regras do formulário."""
        found = queryset.exclude(pk=request.user.pk).exclude(pk__in=User.objects.removed())
        return found if request.user.is_superuser else found.filter(is_superuser=False)

    def _log_all(self, request, users, message):
        for user in users:
            self.log_change(request, user, message)

    @admin.action(description=_("Desativar usuários selecionados"), permissions=["change"])
    def deactivate_users(self, request, queryset):
        """Desativa em vez de excluir: usuários nunca são apagados (ver models.py)."""
        users = list(self._editable(request, queryset).filter(is_active=True))
        User.objects.filter(pk__in=[user.pk for user in users]).update(is_active=False)
        self._log_all(request, users, _("Desativado."))
        self.message_user(
            request,
            ngettext("%(count)d usuário desativado.", "%(count)d usuários desativados.", len(users))
            % {"count": len(users)},
            messages.SUCCESS,
        )

    @admin.action(description=_("Reativar usuários selecionados"), permissions=["change"])
    def reactivate_users(self, request, queryset):
        users = list(self._editable(request, queryset).filter(is_active=False))
        User.objects.filter(pk__in=[user.pk for user in users]).update(is_active=True)
        self._log_all(request, users, _("Reativado."))
        self.message_user(
            request,
            ngettext("%(count)d usuário reativado.", "%(count)d usuários reativados.", len(users))
            % {"count": len(users)},
            messages.SUCCESS,
        )

    @admin.action(description=_("Enviar link de redefinição de senha"), permissions=["change"])
    def send_password_reset(self, request, queryset):
        users = list(self._editable(request, queryset).filter(is_active=True))
        # O formulário do Django ignora quem não tem senha definida.
        users = [user for user in users if user.has_usable_password()]
        for user in users:
            form = PasswordResetForm({"email": user.email})
            form.is_valid()
            form.save(
                request=request,
                use_https=request.is_secure(),
                subject_template_name="registration/password_reset_subject.txt",
                email_template_name="registration/password_reset_email.txt",
                html_email_template_name="registration/password_reset_email.html",
            )
        self._log_all(request, users, _("Link de redefinição de senha enviado."))
        self.message_user(
            request,
            ngettext("%(count)d link enviado.", "%(count)d links enviados.", len(users))
            % {"count": len(users)},
            messages.SUCCESS,
        )
