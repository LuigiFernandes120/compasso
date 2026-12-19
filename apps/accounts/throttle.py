"""
Limitação de tentativas de login (proteção básica contra força bruta).

Regra (fase 02): **5 falhas em 15 minutos** para o mesmo par (e-mail normalizado + IP)
bloqueiam novas tentativas por **15 minutos**, mesmo com a senha correta. Um login bem
sucedido zera o contador.

Por que o par e-mail + IP? Só o e-mail permitiria que qualquer pessoa bloqueasse a conta
de outra digitando senhas erradas; só o IP bloquearia uma rede inteira (escola, empresa).
O par limita o ataque a uma conta a partir de um ponto sem esses efeitos colaterais.

Os contadores ficam no cache do Django (`LocMemCache` em settings). Em produção, com mais
de um processo, o cache precisaria ser compartilhado (Redis/Memcached/banco), senão cada
processo teria o próprio contador (DA-016).
"""

import hashlib
import math
import time

from django.core.cache import cache

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60  # janela em que as falhas são somadas
BLOCK_SECONDS = 15 * 60  # duração do bloqueio

_PREFIX = "login-throttle"


def client_ip(request) -> str:
    """
    IP de quem fez a requisição.

    Usa só `REMOTE_ADDR`. Não lemos `X-Forwarded-For`: sem um proxy reverso confiável
    na frente (não há deploy), esse cabeçalho é escolhido pelo próprio cliente e
    serviria para burlar o limite trocando o "IP" a cada tentativa.
    """
    if request is None:
        return "unknown"
    return request.META.get("REMOTE_ADDR") or "unknown"


def _key(kind: str, email: str, ip: str) -> str:
    # Hash para não guardar o e-mail em claro nas chaves do cache e manter o tamanho
    # da chave fixo (alguns backends limitam a 250 caracteres).
    raw = f"{(email or '').strip().lower()}|{ip}".encode()
    return f"{_PREFIX}:{kind}:{hashlib.sha256(raw).hexdigest()}"


def blocked_seconds_left(email: str, ip: str) -> int:
    """Segundos restantes de bloqueio (0 = liberado)."""
    until = cache.get(_key("blocked", email, ip))
    if until is None:
        return 0
    return max(0, math.ceil(until - time.time()))


def is_blocked(email: str, ip: str) -> bool:
    return blocked_seconds_left(email, ip) > 0


def register_failure(email: str, ip: str) -> int:
    """Conta uma falha; na 5ª dentro da janela, ativa o bloqueio. Devolve o total."""
    failures_key = _key("failures", email, ip)
    # add() só grava se a chave não existe: a janela começa na primeira falha e não é
    # renovada pelas seguintes (janela fixa), então 5 falhas espalhadas por mais de
    # 15 minutos não bloqueiam.
    cache.add(failures_key, 0, timeout=WINDOW_SECONDS)
    try:
        failures = cache.incr(failures_key)
    except ValueError:
        # A chave expirou entre o add() e o incr(): começa uma janela nova.
        cache.set(failures_key, 1, timeout=WINDOW_SECONDS)
        failures = 1
    if failures >= MAX_FAILURES:
        cache.set(_key("blocked", email, ip), time.time() + BLOCK_SECONDS, timeout=BLOCK_SECONDS)
        # O contador recomeça depois do bloqueio, em vez de bloquear de novo na 1ª falha.
        cache.delete(failures_key)
    return failures


def reset(email: str, ip: str) -> None:
    """Login bem-sucedido: esquece as falhas anteriores."""
    cache.delete_many([_key("failures", email, ip), _key("blocked", email, ip)])


def minutes_left(seconds: int) -> int:
    """Arredonda para cima, para a mensagem nunca dizer "0 minutos"."""
    return max(1, math.ceil(seconds / 60))
