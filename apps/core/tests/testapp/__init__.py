"""
App usado só nos testes do `core` (instalado em config/settings/test.py).

Os modelos abstratos não podem ser testados sozinhos: precisam de um modelo concreto
com tabela. Este app não tem migrations de propósito: o executor de testes cria a
tabela direto (`run_syncdb`), e o `makemigrations` nunca o enxerga em dev/prod.
"""
