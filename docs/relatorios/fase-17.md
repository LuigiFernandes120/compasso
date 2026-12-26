# Relatório da fase 17 — Notificações e calendário

- **Data:** 26/12/2026
- **Branch:** `fase/17-notificacoes-calendario`, criada a partir da `main` em `b9bded1` (fase 16 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 17 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Notificações** para os eventos da tabela do plano: tarefas, prazos, convites, comentários, etapas, vínculos de empresário, direitos e pagamentos. Só saem depois do commit, nunca para quem agiu, e uma falha vai para o log sem afetar a ação.
- **Sino** no topo, com o número de não lidas atualizado a cada 60 s e as 10 últimas, utilizável pelo teclado. `/notificacoes/` tem filtros e "Marcar todas como lidas".
- **`check_deadlines`**, que avisa sobre tarefas a vencer em até 2 dias ou vencidas, sem repetir; **`purge_notifications`**, que apaga as lidas há mais de 90 dias. Os dois aceitam `--dry-run`.
- **`docs/agendamento.md`**: como agendar os quatro comandos no Linux, macOS e Windows.
- **Calendário** (`/calendario/`), de domingo a sábado, com prazos e lançamentos, "Minhas tarefas" ou "Todas as visíveis" e um modal com os itens do dia.
- **Home:** cartão de notificações recentes e link para o calendário.

## Decisões do agente

- **DA-122:** o aviso de convite não traz o título nem o link; a resposta continua sendo pelo e-mail.
- **DA-123:** os avisos não trazem o texto dos comentários.
- **DA-124:** quem perdeu o acesso à composição não é avisado sobre ela.
- **DA-125:** abrir uma notificação é um link comum, que a marca como lida.
- **DA-126:** `?tarefa=<id>` abre a composição com a tarefa na tela.
- **DA-127:** com a sessão expirada, o sino para de perguntar.
- **DA-128:** a limpeza guarda o aviso de vencimento enquanto a tarefa estiver aberta.
- **DA-129:** no calendário, o mais urgente aparece primeiro.
- **DA-130:** o Admin não mostra o conteúdo das notificações.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 376 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 2179 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 2179 testes coletados.

Testes de fases anteriores alterados: o menu, as rotas protegidas e a varredura de acesso ganharam as telas novas; o limite de consultas da home subiu de 9 para 10, por causa do cartão de notificações.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Foram 24 verificações com duas contas, todas ok.

| Passo | Resultado |
|---|---|
| Ana atribui tarefa, comenta, muda a etapa e convida Bruno | ok: o sino de Bruno vai de 1 a 4; o de Ana fica em 0 |
| Abrir o sino e uma notificação só com o teclado | ok: abre a tarefa certa e a marca como lida |
| `check_deadlines` duas vezes | ok: 4 avisos de prazo e 1 de vencida; depois, 0 e 0 |
| "Marcar todas como lidas" | ok: o contador some |
| Novo comentário com a página de Bruno parada | ok: o contador muda sozinho em até 60 s |
| Calendário: +N, modal do dia, filtros e virada de ano | ok |
| Sessão expirada | ok: o sino não mostra a tela de login |
| Agendar os comandos no cron ou no Windows | **não feito**: não mexi no agendador da máquina, e os exemplos de Windows e macOS não foram testados |

O roteiro da fase 16 foi repetido, sem falhas.

## Pendências, riscos e backlog

- **Os avisos de prazo dependem do agendamento:** sem o `check_deadlines` rodando todo dia, eles não aparecem.
- Marcar um disco como lançado avisa uma mudança de etapa por faixa. Juntar esses avisos está no backlog.
- Um aviso continua na lista depois que o item é excluído ou o acesso é retirado; o link responde 404.
- Há migration nova em `notifications`: rode `python manage.py migrate` antes de revisar.
