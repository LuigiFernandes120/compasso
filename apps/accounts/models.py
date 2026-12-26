"""
Modelo de usuário do Compasso.

O login é feito por e-mail (D-016), então o `username` padrão do Django não
existe. O modelo foi criado antes da primeira migration do projeto porque trocar
`AUTH_USER_MODEL` depois exige reescrever o banco inteiro.

Usuários nunca são apagados fisicamente: a exclusão de conta (fase 19) anonimiza
o registro, e as chaves estrangeiras para `User` usam `PROTECT`.
"""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# Domínio dos registros anônimos. `.local` não existe na internet: nada é enviado para lá.
REMOVED_DOMAIN = "invalid.local"


class UserManager(BaseUserManager):
    """Cria usuários identificados pelo e-mail."""

    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        """
        Normaliza o e-mail inteiro para minúsculas e sem espaços nas pontas.

        O `normalize_email` do Django só baixa a caixa do domínio. Como o e-mail é o
        login e a unicidade não diferencia maiúsculas (ver `Meta.constraints`),
        guardar tudo em minúsculas evita que "Ana@x.com" e "ana@x.com" pareçam
        contas diferentes na interface.
        """
        email = super().normalize_email(email or "")
        return email.strip().lower()

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError(_("O e-mail é obrigatório."))
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        # Senha vazia ou ausente gera uma senha inutilizável (a pessoa não consegue
        # entrar até definir uma), em vez de salvar uma senha em branco.
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.full_clean(exclude=["password"])
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("O superusuário precisa ter is_staff=True."))
        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("O superusuário precisa ter is_superuser=True."))
        if not password:
            # Um administrador sem senha não conseguiria entrar no Admin.
            raise ValueError(_("O superusuário precisa de uma senha."))
        return self._create_user(email, password, **extra_fields)

    def removed(self):
        """Registros anônimos de quem excluiu a conta."""
        return self.filter(email__endswith=f"@{REMOVED_DOMAIN}")

    def get_by_natural_key(self, username):
        # O login (Admin, authenticate) não deve depender da caixa do e-mail digitado.
        return self.get(email__iexact=self.normalize_email(username))


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(_("e-mail"), max_length=254, unique=True)
    full_name = models.CharField(_("nome completo"), max_length=150, blank=True)
    is_active = models.BooleanField(
        _("ativo"),
        default=True,
        help_text=_("Desmarque em vez de excluir a conta."),
    )
    is_staff = models.BooleanField(
        _("equipe"),
        default=False,
        help_text=_("Permite entrar no Admin da plataforma."),
    )
    onboarding_completed = models.BooleanField(_("onboarding concluído"), default=False)
    date_joined = models.DateTimeField(_("data de cadastro"), default=timezone.now)
    # Vazios em contas criadas pelo terminal. Nas anteriores à fase 19, a data é a do
    # cadastro e a versão fica vazia: ninguém aceitou uma versão numerada naquela época.
    terms_accepted_at = models.DateTimeField(_("termos aceitos em"), null=True, blank=True)
    terms_version = models.CharField(_("versão dos termos"), max_length=20, blank=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    # Campos pedidos pelo createsuperuser além do e-mail e da senha: nenhum.
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = _("usuário")
        verbose_name_plural = _("usuários")
        ordering = ["email"]
        constraints = [
            # Garante no banco que "A@x.com" e "a@x.com" não coexistam, mesmo que
            # alguém grave sem passar pelo manager (ex.: update() direto).
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
        ]

    def __str__(self):
        return self.email

    def clean(self):
        super().clean()
        self.email = self.__class__.objects.normalize_email(self.email)

    @property
    def is_removed(self) -> bool:
        """Conta excluída pela própria pessoa: sobrou só o registro anônimo (deletion.py)."""
        return self.email.endswith(f"@{REMOVED_DOMAIN}")

    def get_full_name(self):
        return self.full_name or self.email

    def get_short_name(self):
        return self.full_name.split(" ")[0] if self.full_name else self.email
