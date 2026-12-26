# Relatório da fase 16 — Controle financeiro geral

- **Data:** 26/12/2026
- **Branch:** `fase/16-financeiro`, criada a partir da `main` em `882406c` (fase 15 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 16 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Despesas** pessoais, de lançamento ou de projeto, com categoria, música, participante e comprovante opcional (PDF, PNG ou JPG, até 10 MB). Cadastro e edição em modal, filtros, lixeira e CSV.
- **Visão geral** (`/financeiro/`) por escopo (pessoal, artista, lançamento ou projeto) e período: receitas, despesas, saldo, "a receber" (no pessoal), três gráficos e CSV por mês.
- **Aba "Financeiro" do lançamento:** orçamento previsto × realizado por categoria, com barras e alerta, retorno (ROI), despesas e CSV.
- **Permissões por escopo**, no objeto e na consulta, com as mesmas regras nas telas, nos relatórios e nos arquivos.
- **Menu "Financeiro"**, atalho "Adicionar despesa" e botão no projeto.

## Decisões do agente

- **DA-111:** o financeiro do lançamento é só do proprietário do artista; o membro não vê.
- **DA-112:** o saldo pessoal conta só o que já foi pago.
- **DA-113:** músicas cujo financeiro a pessoa não vê ficam fora das receitas, com aviso.
- **DA-114:** o escopo do artista soma os lançamentos e as músicas dele.
- **DA-115:** só despesas de projeto entram na atividade, sem valores.
- **DA-116:** o empresário lê despesas, inclusive as pessoais dos membros, mas não abre comprovantes.
- **DA-117:** despesas em reais, sem data futura.
- **DA-118:** orçamento em branco é diferente de zero.
- **DA-119:** o saldo acumulado começa do zero no período escolhido.
- **DA-120:** as despesas acompanham o lançamento ou projeto na lixeira e na exclusão definitiva.
- **DA-121:** a busca global não inclui despesas.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 360 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 2114 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 2114 testes coletados.

Testes de fases anteriores alterados: o menu, as rotas protegidas, a varredura de acesso e as permissões de lançamento ganharam o financeiro.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Foram 26 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| Cadastrar 6 despesas (2 pessoais, 3 de lançamento, 1 de projeto) | ok: total de R$ 1.630,40 |
| Comprovante falso; comprovante PDF | ok: recusado; aceito e aberto |
| Editar, excluir e restaurar uma despesa | ok |
| Orçamento: estúdio igual, videoclipe acima, divulgação abaixo | ok: alerta só no videoclipe (R$ 50,50; 12,63%) |
| Retorno do lançamento | ok: R$ 1.000,00 − R$ 1.150,50 = −R$ 150,50; −13,08% |
| Três gráficos, nos temas claro e escuro | ok |
| Marcar um recebimento como pago | ok: o saldo pessoal foi de −R$ 399,90 para R$ 100,10 |
| Outra pessoa abre o financeiro | ok: lista vazia, e 404 no lançamento |
| Abrir os CSVs no Excel ou LibreOffice | **não feito**: nenhum dos dois está instalado nesta máquina |

O código dos gráficos, o CSV e a entrega de comprovantes são compartilhados com as fases 13 e 15. Os roteiros dessas fases foram repetidos depois da mudança, sem falhas.

## Pendências, riscos e backlog

- **Privacidade, para decidir:** quando o proprietário de um artista libera o financeiro ao empresário, este passa a ler também as despesas pessoais dos **outros membros**, sem que eles autorizem. É o que o plano e `docs/permissoes.md` pedem; pedir a autorização de cada membro está no backlog.
- **Risco:** um lançamento ou projeto que fica 30 dias na lixeira leva junto as despesas.
- O CSV agora grava valores como número (`-40,00`), sem o apóstrofo que protege textos; vale também para o relatório da fase 15.
- Há migrations novas em `finance` e `projects`: rode `python manage.py migrate` antes de revisar.
