# Relatório da fase 15 — Receitas, royalties e pagamentos

- **Data:** 26/12/2026
- **Branch:** `fase/15-royalties`, criada a partir da `main` em `c27a417` (fase 14 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 15 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Receitas** por música, plataforma e período, em real ou dólar com cotação. O líquido é dividido pela divisão de direitos que vale no início do período.
- **Divisão exata** pelo método do maior resto (`rights/allocation.py`), só com inteiros: a soma das partes é sempre igual ao líquido.
- **Aba "Receitas"** na composição, com prévia da divisão antes de salvar. A prévia usa a mesma função do lançamento.
- **Pagamentos** por participante, com data e comprovante opcional (PDF, PNG ou JPG, até 10 MB), entregue só por view autenticada. Uma receita com pagamento não muda de valor.
- **"Meus recebimentos"** (`/recebimentos/`): cada titular vê só a própria parte, com totais por moeda e filtros.
- **Relatório** (`/direitos/receitas/`) por mês, música e plataforma, com gráficos e CSV.

## Decisões do agente

- **DA-103:** `hypothesis` entra nas dependências de desenvolvimento.
- **DA-104:** quem tem dois papéis na divisão recebe uma parte só.
- **DA-105:** nova ação `EDIT_FINANCE`; o empresário com permissão de financeiro só lê e não vê comprovantes.
- **DA-106:** sem acesso às composições, esse empresário vê as receitas só no relatório.
- **DA-107:** mudar só as notas não refaz a divisão gravada.
- **DA-108:** desfazer um pagamento apaga o comprovante.
- **DA-109:** a receita conta no mês em que o período começa.
- **DA-110:** as receitas acompanham a composição na lixeira e na exclusão definitiva.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 343 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 2017 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 2017 testes coletados. O `pre-commit` também passou.

Numa rodada anterior, um teste novo falhou de forma intermitente: ele procurava `a.jpg` dentro de um nome aleatório, que às vezes termina em "a". O teste foi corrigido; o código não tinha defeito.

Testes de fases anteriores alterados: a lista de abas, a matriz de permissões e a varredura de acesso ganharam as receitas.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Foram 25 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| R$ 1.000 − 100 − 50: prévia e lançamento | ok: 425,00 / 255,00 / 170,00 |
| US$ 100 sem cotação e com 5,20 | ok: recusado; depois R$ 260,00 / 156,00 / 104,00 |
| Receita de fonograma sem divisão | ok: pede a divisão |
| Comprovante falso; comprovante PDF | ok: recusado; aceito |
| Editar com pagamento; desfazer o pagamento | ok: só as notas; volta a permitir a edição |
| "Meus recebimentos" na conta do participante | ok: só a parte dele, com comprovante |
| Relatório, gráficos e CSV | ok: R$ 850,00 + R$ 520,00 = R$ 1.370,00 |
| Abrir o CSV no Excel ou LibreOffice | **não feito**: nenhum dos dois está instalado nesta máquina |

O cartão de gráfico do painel da fase 13 virou um componente comum. O roteiro daquela fase foi repetido depois da mudança: 23 verificações, todas ok.

## Pendências, riscos e backlog

- **Risco:** excluir uma composição e deixá-la 30 dias na lixeira apaga também as receitas e o histórico de pagamentos. Está no backlog impedir ou avisar.
- Lançamentos e pagamentos não aparecem na atividade da música (backlog).
- Com 12 abas, as últimas ficam fora da vista em 1366 px; a barra rola.
- Há migration nova em `rights` e dependência nova de desenvolvimento: rode `uv sync` e `python manage.py migrate` antes de revisar.
