"""
Dados de demonstração (fase 20), criados pelo comando `seed_demo`.

- `content.py`: textos e tabelas (músicas, letras, tarefas);
- `media.py`: áudio, capas e comprovantes gerados na hora;
- `build.py`: monta o cenário pelos mesmos serviços que as telas usam;
- `reset.py`: apaga o que é das contas de demonstração.

Tudo pertence a contas `@demo.compasso.test`. O domínio `.test` é reservado (RFC 2606): nunca é
o e-mail de alguém, e por isso serve de marca para a limpeza.
"""

DEMO_DOMAIN = "demo.compasso.test"
# Só para uso local: está no README, e o comando se recusa a rodar com DEBUG=False.
DEMO_PASSWORD = "compasso-demo-2026"


def demo_email(name: str) -> str:
    return f"{name}@{DEMO_DOMAIN}"
