"""
Limites de tentativas (proteção básica contra abuso), sem dependências externas.

Dois limites usam a mesma mecânica (`RateLimit`):

- **LOGIN** (fase 02): 5 falhas em 15 minutos para o mesmo par (e-mail normalizado + IP)
  bloqueiam novas tentativas por 15 minutos, mesmo com a senha correta. Um login bem
  sucedido zera o contador. Por que o par? Só o e-mail permitiria que qualquer pessoa
  bloqueasse a conta de outra; só o IP bloquearia uma rede inteira (escola, empresa).
- **PASSWORD_RESET**: 5 pedidos de "esqueci a senha" por hora a partir do mesmo IP
  bloqueiam novos pedidos por 1 hora. Evita usar o formulário para disparar e-mails em
  massa para terceiros. Aqui a chave é só o IP: o objetivo é limitar quem envia, e o
  e-mail digitado pode ser qualquer um (DA-021).

Os contadores ficam no cache do Django (`LocMemCache` em settings). Em produção, com mais
de um processo, o cache precisaria ser compartilhado (Redis/Memcached/banco), senão cada
processo teria o próprio contador (DA-016).
"""

import hashlib
import math
import time
from dataclasses import dataclass

from django.core.cache import cache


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


def minutes_left(seconds: int) -> int:
    """Arredonda para cima, para a mensagem nunca dizer "0 minutos"."""
    return max(1, math.ceil(seconds / 60))


@dataclass(frozen=True)
class RateLimit:
    """
    `max_hits` eventos dentro de `window` segundos bloqueiam por `block` segundos.

    A janela é **fixa**: começa no 1º evento e não é renovada pelos seguintes, então
    eventos espalhados por mais tempo que a janela não somam. Ao bloquear, o contador
    recomeça do zero (depois do bloqueio, não se bloqueia de novo no 1º evento).
    """

    scope: str
    max_hits: int
    window: int
    block: int

    def _key(self, kind: str, *parts: str) -> str:
        # Hash para não guardar e-mails em claro nas chaves do cache e manter o tamanho
        # da chave fixo (alguns backends limitam a 250 caracteres).
        raw = "|".join((p or "").strip().lower() for p in parts).encode()
        return f"throttle:{self.scope}:{kind}:{hashlib.sha256(raw).hexdigest()}"

    def seconds_left(self, *parts: str) -> int:
        """Segundos restantes de bloqueio (0 = liberado)."""
        until = cache.get(self._key("blocked", *parts))
        if until is None:
            return 0
        return max(0, math.ceil(until - time.time()))

    def is_blocked(self, *parts: str) -> bool:
        return self.seconds_left(*parts) > 0

    def hit(self, *parts: str) -> int:
        """Registra um evento; ao atingir o máximo na janela, bloqueia. Devolve o total."""
        hits_key = self._key("hits", *parts)
        # add() só grava se a chave não existe: é o que torna a janela fixa.
        cache.add(hits_key, 0, timeout=self.window)
        try:
            hits = cache.incr(hits_key)
        except ValueError:
            # A chave expirou entre o add() e o incr(): começa uma janela nova.
            cache.set(hits_key, 1, timeout=self.window)
            hits = 1
        if hits >= self.max_hits:
            cache.set(self._key("blocked", *parts), time.time() + self.block, timeout=self.block)
            cache.delete(hits_key)
        return hits

    def reset(self, *parts: str) -> None:
        cache.delete_many([self._key("hits", *parts), self._key("blocked", *parts)])


# Partes da chave: (e-mail, ip).
LOGIN = RateLimit("login", max_hits=5, window=15 * 60, block=15 * 60)
# Partes da chave: (ip,).
PASSWORD_RESET = RateLimit("password-reset", max_hits=5, window=60 * 60, block=60 * 60)
