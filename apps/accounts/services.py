"""
Regras de negócio do app de contas que gravam dados.

Troca de e-mail com confirmação no endereço novo
-------------------------------------------------
1. A pessoa pede a troca informando o e-mail novo e a senha atual.
2. Enviamos ao endereço **novo** um link com um token assinado (válido por 24 h).
3. Logada na mesma conta, ela abre o link e confirma; só então o e-mail muda.
4. O endereço **antigo** recebe um aviso, para o caso de a troca não ter sido feita
   pela dona da conta.

O token é assinado com a `SECRET_KEY` (`django.core.signing`), então não precisa de
tabela no banco. Ele carrega o e-mail antigo: depois da troca, o e-mail da conta já não
é o do token e o mesmo link deixa de valer (uso único sem guardar estado).
"""

from django.core import signing
from django.core.mail import EmailMultiAlternatives, send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.translation import gettext as _

from .deletion import DeletionError, delete_account
from .models import User

__all__ = [
    "DeletionError",
    "EmailChangeError",
    "confirm_email_change",
    "delete_account",
    "make_email_change_token",
    "read_email_change_token",
    "send_email_change_confirmation",
]

EMAIL_CHANGE_SALT = "accounts.email_change"
EMAIL_CHANGE_MAX_AGE = 60 * 60 * 24  # 24 horas


class EmailChangeError(Exception):
    """Link de troca de e-mail inválido, expirado, já usado ou de outra conta."""


def make_email_change_token(user: User, new_email: str) -> str:
    payload = {"user": user.pk, "old": user.email, "new": new_email}
    return signing.dumps(payload, salt=EMAIL_CHANGE_SALT, compress=True)


def read_email_change_token(token: str, user: User) -> str:
    """
    Valida o token para `user` e devolve o e-mail novo.

    Lança `EmailChangeError` (com mensagem para a interface) se a assinatura não
    conferir, se passou de 24 h, se o link é de outra conta ou se já foi usado.
    """
    try:
        payload = signing.loads(token, salt=EMAIL_CHANGE_SALT, max_age=EMAIL_CHANGE_MAX_AGE)
    except signing.SignatureExpired as exc:
        raise EmailChangeError(_("Este link expirou. Peça a troca de e-mail de novo.")) from exc
    except signing.BadSignature as exc:
        raise EmailChangeError(_("Este link de confirmação é inválido.")) from exc

    if payload.get("user") != user.pk:
        raise EmailChangeError(_("Este link foi gerado para outra conta."))
    if payload.get("old") != user.email:
        # O e-mail da conta mudou depois que o link foi gerado (inclusive por este link).
        raise EmailChangeError(_("Este link já foi usado ou não vale mais."))
    return payload["new"]


def send_email_change_confirmation(request, user: User, new_email: str) -> None:
    token = make_email_change_token(user, new_email)
    context = {
        "user": user,
        "new_email": new_email,
        "confirm_url": request.build_absolute_uri(
            reverse("accounts:email_change_confirm", kwargs={"token": token})
        ),
    }
    message = EmailMultiAlternatives(
        subject=_("Compasso: confirme seu novo e-mail"),
        body=render_to_string("registration/email_change_email.txt", context),
        to=[new_email],
    )
    message.attach_alternative(
        render_to_string("registration/email_change_email.html", context), "text/html"
    )
    message.send()


@transaction.atomic
def confirm_email_change(user: User, token: str) -> str:
    """Aplica a troca descrita no token e avisa o endereço antigo. Devolve o e-mail novo."""
    new_email = read_email_change_token(token, user)
    # Trava a linha do usuário: duas confirmações simultâneas não gravam as duas.
    locked = User.objects.select_for_update().get(pk=user.pk)
    if User.objects.filter(email__iexact=new_email).exclude(pk=locked.pk).exists():
        # Alguém se cadastrou com esse e-mail entre o pedido e a confirmação.
        raise EmailChangeError(_("Esse e-mail passou a ser usado por outra conta."))

    old_email = locked.email
    locked.email = new_email
    locked.save(update_fields=["email"])
    user.email = new_email  # mantém o objeto da requisição em sincronia

    send_mail(
        subject=_("Compasso: o e-mail da sua conta foi alterado"),
        message=render_to_string(
            "registration/email_changed_notice.txt",
            {"user": locked, "old_email": old_email, "new_email": new_email},
        ),
        from_email=None,
        recipient_list=[old_email],
    )
    return new_email
