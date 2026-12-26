from datetime import timedelta

import pytest
import time_machine
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.accounts import throttle
from conftest import PASSWORD

LOGIN = reverse("accounts:login")
IP = "10.0.0.1"


class TestThrottleUnit:
    def test_counts_failures_and_blocks_on_fifth(self):
        for expected in range(1, 5):
            assert throttle.LOGIN.hit("a@x.com", IP) == expected
            assert not throttle.LOGIN.seconds_left("a@x.com", IP)

        throttle.LOGIN.hit("a@x.com", IP)

        assert throttle.LOGIN.seconds_left("a@x.com", IP)
        assert 0 < throttle.LOGIN.seconds_left("a@x.com", IP) <= 15 * 60

    def test_key_ignores_email_case_and_spaces(self):
        for _ in range(5):
            throttle.LOGIN.hit("  A@X.com ", IP)

        assert throttle.LOGIN.seconds_left("a@x.com", IP)

    def test_other_ip_or_other_email_is_not_blocked(self):
        for _ in range(5):
            throttle.LOGIN.hit("a@x.com", IP)

        assert not throttle.LOGIN.seconds_left("a@x.com", "10.0.0.2")
        assert not throttle.LOGIN.seconds_left("b@x.com", IP)

    def test_block_expires_after_15_minutes(self):
        start = timezone.now()
        with time_machine.travel(start, tick=False):
            for _ in range(5):
                throttle.LOGIN.hit("a@x.com", IP)
            assert throttle.LOGIN.seconds_left("a@x.com", IP)

        with time_machine.travel(start + timedelta(minutes=14, seconds=59), tick=False):
            assert throttle.LOGIN.seconds_left("a@x.com", IP)

        with time_machine.travel(start + timedelta(minutes=15, seconds=1), tick=False):
            assert not throttle.LOGIN.seconds_left("a@x.com", IP)

    def test_failures_outside_window_do_not_add_up(self):
        start = timezone.now()
        with time_machine.travel(start, tick=False):
            for _ in range(4):
                throttle.LOGIN.hit("a@x.com", IP)

        with time_machine.travel(start + timedelta(minutes=16), tick=False):
            # A janela da 1ª falha expirou: esta conta como a 1ª de uma janela nova.
            assert throttle.LOGIN.hit("a@x.com", IP) == 1
            assert not throttle.LOGIN.seconds_left("a@x.com", IP)

    def test_reset_clears_failures_and_block(self):
        for _ in range(5):
            throttle.LOGIN.hit("a@x.com", IP)

        throttle.LOGIN.reset("a@x.com", IP)

        assert not throttle.LOGIN.seconds_left("a@x.com", IP)
        assert throttle.LOGIN.hit("a@x.com", IP) == 1

    def test_counter_restarts_after_block(self):
        for _ in range(5):
            throttle.LOGIN.hit("a@x.com", IP)

        # Após o bloqueio, o contador de falhas recomeça do zero.
        assert throttle.LOGIN.hit("a@x.com", IP) == 1

    def test_client_ip_uses_remote_addr_only(self):
        request = RequestFactory().get("/", REMOTE_ADDR="1.2.3.4", HTTP_X_FORWARDED_FOR="9.9.9.9")

        assert throttle.client_ip(request) == "1.2.3.4"
        assert throttle.client_ip(None) == "unknown"

    @pytest.mark.parametrize(("seconds", "minutes"), [(1, 1), (60, 1), (61, 2), (900, 15)])
    def test_minutes_left_rounds_up(self, seconds, minutes):
        assert throttle.minutes_left(seconds) == minutes


@pytest.mark.django_db
class TestThrottleOnLogin:
    def _fail(self, client, times):
        for _ in range(times):
            client.post(LOGIN, {"email": "ana@exemplo.com", "password": "errada"})

    def test_sixth_attempt_is_blocked_even_with_correct_password(self, client, user):
        self._fail(client, 5)

        response = client.post(LOGIN, {"email": "ana@exemplo.com", "password": PASSWORD})

        assert response.status_code == 200
        assert "Muitas tentativas de login" in response.text
        assert "15 minutos" in response.text
        assert "_auth_user_id" not in client.session

    def test_fifth_failure_already_shows_block_message(self, client, user):
        self._fail(client, 4)

        response = client.post(LOGIN, {"email": "ana@exemplo.com", "password": "errada"})

        assert "Muitas tentativas de login" in response.text

    def test_login_works_again_after_block_expires(self, client, user):
        start = timezone.now()
        with time_machine.travel(start, tick=False):
            self._fail(client, 5)

        with time_machine.travel(start + timedelta(minutes=16), tick=False):
            response = client.post(LOGIN, {"email": "ana@exemplo.com", "password": PASSWORD})

        assert response.status_code == 302

    def test_success_resets_counter(self, client, user):
        self._fail(client, 4)
        client.post(LOGIN, {"email": "ana@exemplo.com", "password": PASSWORD})
        client.post(reverse("accounts:logout"))

        # Mais 4 falhas não bloqueiam: o sucesso anterior zerou a contagem.
        self._fail(client, 4)
        response = client.post(LOGIN, {"email": "ana@exemplo.com", "password": PASSWORD})

        assert response.status_code == 302

    def test_unknown_email_is_also_throttled(self, client, db):
        for _ in range(5):
            client.post(LOGIN, {"email": "ninguem@exemplo.com", "password": "x"})

        response = client.post(LOGIN, {"email": "ninguem@exemplo.com", "password": "x"})

        assert "Muitas tentativas de login" in response.text


@pytest.mark.django_db
class TestPasswordResetThrottle:
    URL = reverse("accounts:password_reset")

    def _request(self, client, email="ana@exemplo.com", ip=IP):
        return client.post(self.URL, {"email": email}, REMOTE_ADDR=ip)

    def test_five_requests_per_hour_then_blocked(self, client, user):
        from django.core import mail

        for _ in range(5):
            assert self._request(client).status_code == 302

        response = self._request(client)

        assert response.status_code == 200
        assert "Muitos pedidos de redefinição de senha" in response.text
        assert "60 minutos" in response.text
        assert len(mail.outbox) == 5  # o 6º pedido não enviou e-mail

    def test_limit_is_per_ip_and_counts_any_email(self, client, user):
        for i in range(5):
            self._request(client, email=f"qualquer{i}@exemplo.com")

        # Mesmo IP, outro e-mail: bloqueado (limita quem envia, não o destinatário).
        assert "Muitos pedidos" in self._request(client).text
        # Outro IP: liberado.
        assert self._request(client, ip="10.9.9.9").status_code == 302

    def test_block_expires_after_one_hour(self, client, user):
        start = timezone.now()
        with time_machine.travel(start, tick=False):
            for _ in range(5):
                self._request(client)

        with time_machine.travel(start + timedelta(minutes=61), tick=False):
            assert self._request(client).status_code == 302

    def test_invalid_email_does_not_count(self, client, db):
        for _ in range(6):
            client.post(self.URL, {"email": "nao-e-email"}, REMOTE_ADDR=IP)

        assert not throttle.PASSWORD_RESET.seconds_left(IP)
