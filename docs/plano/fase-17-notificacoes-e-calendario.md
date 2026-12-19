# Fase 17 — Notificações e calendário

**Branch:** `fase/17-notificacoes-calendario` · **Depende de:** fase 16 · **Tamanho:** L

## Objetivo
Avisar as pessoas, dentro do sistema, sobre o que importa (atribuições, prazos, convites, comentários, mudanças de etapa, pedidos de aceite) e oferecer um calendário de prazos e lançamentos.

## Leia antes
`docs/decisoes.md` (D-032, D-033), `docs/modelo-de-dados.md` (`Notification`).

## Tarefas

- [ ] **17.1 Modelo e migration**: `Notification` com índice `(recipient, read_at, created_at)` e restrição única parcial `(recipient, dedupe_key)` quando `dedupe_key` não é vazio.
- [ ] **17.2 Serviço** `notifications.services.notify(recipient, kind, title, body="", url="", dedupe_key="", actor=None)`:
  - **Não notifica o próprio ator** (`recipient == actor`).
  - `dedupe_key` repetida é ignorada silenciosamente (`get_or_create`/`ON CONFLICT DO NOTHING`).
  - `notify_many` para listas de destinatários, em lote.
  - Nunca levanta exceção para o chamador (falha de notificação não pode quebrar a ação principal); registrar em log.
- [ ] **17.3 Retrofit de eventos** (usar `transaction.on_commit` para só notificar após o commit):
  | Evento | Destinatários |
  |---|---|
  | Tarefa atribuída | responsável |
  | Tarefa concluída | quem criou a tarefa e `owner`/`admin` da composição |
  | Prazo próximo / vencida | responsável (via comando, 17.5) |
  | Convite para composição/projeto | usuário existente com o e-mail do convite |
  | Comentário novo | membros com papel ≥ commenter (exceto o autor) |
  | Mudança de etapa | membros com papel ≥ editor (exceto quem mudou) |
  | Pedido de vínculo de empresário | usuário convidado |
  | Resposta ao vínculo | owner do perfil artístico |
  | Aceite de participação pendente (direitos) | usuário vinculado ao participante |
  | Participação recusada/aceita | autor da divisão |
  | Pagamento marcado como pago | usuário vinculado ao participante |
  Cada texto em pt-BR, curto, com URL direta para o item.
- [ ] **17.4 UI**: sino no topo com **contador de não lidas** atualizado por HTMX (`hx-trigger="load, every 60s"`), menu suspenso com as 10 últimas, link “Ver todas” (`/notificacoes/`: lista paginada, filtro lidas/não lidas, “marcar todas como lidas”). Clicar em uma notificação marca como lida e leva ao `url`. Acessível por teclado.
- [ ] **17.5 Comando `check_deadlines`** (idempotente):
  - Tarefas não concluídas com `due_date` entre hoje e hoje+2 → `task_due_soon`, `dedupe_key = "due_soon:<task_id>:<due_date>"`.
  - Tarefas não concluídas com `due_date` < hoje → `task_overdue`, `dedupe_key = "overdue:<task_id>"` (um único aviso).
  - Respeita o fuso `TIME_ZONE`. Opção `--dry-run`. Imprime resumo.
  - `docs/agendamento.md`: como agendar `check_deadlines`, `purge_trash` e `expire_invitations` **no sistema operacional da pessoa** (cron em Linux/macOS e Agendador de Tarefas em Windows; exemplos).
- [ ] **17.6 Calendário** `/calendario/` (app `notifications`, visão “Agenda”): grade mensal renderizada no servidor com `calendar.Calendar(firstweekday=6)`, navegação mês anterior/seguinte por HTMX, botão “Hoje”.
  - Eventos: **prazos de tarefas** (do usuário por padrão; alternância “todas as visíveis”) e **datas de lançamento** (lançamentos visíveis). Cores por tipo e por status (vencida, concluída), legenda, limite de 3 itens por dia com “+N”.
  - Clique abre painel lateral/modal com os itens do dia e links.
  - Widget “Próximos prazos” da home passa a linkar para o calendário.
- [ ] **17.7 Limpeza**: `purge_notifications` (lidas há mais de 90 dias) incluído em `docs/agendamento.md`.

## Critérios de aceite
- Atribuir tarefa a outra pessoa gera notificação para ela e não para você.
- Rodar `check_deadlines` duas vezes seguidas não duplica avisos; uma tarefa vencida só avisa uma vez.
- O contador do sino atualiza sozinho e zera ao “marcar todas como lidas”.
- Calendário mostra corretamente meses de 28 a 31 dias, virada de ano e domingo como primeiro dia.

## Testes obrigatórios
- `notify`: não notifica o ator, deduplicação, falha engolida e logada, `on_commit` (não notifica se a transação desfaz).
- Cada evento do retrofit gera a notificação para os destinatários certos (tabela acima) e **apenas** eles.
- `check_deadlines` com `time-machine`: dentro/fora da janela, vencida, concluída ignorada, idempotência, fuso.
- Views: lista, marcar lida/todas, contador, acesso somente às próprias notificações (404 nas alheias).
- Calendário: grade de meses especiais (fevereiro bissexto, dezembro→janeiro), filtros, permissões (não mostra tarefas/lançamentos invisíveis).

## Verificação
Definição de pronto.

## Roteiro de teste manual
Com duas contas: atribuir tarefa, comentar, mudar etapa, convidar; conferir os sinos. Rodar `python manage.py check_deadlines` com tarefas próximas do prazo.

## Fora de escopo
E-mail, push, notificações em tempo real (WebSocket), preferências por tipo de notificação.

## Ao terminar
Relatório `docs/relatorios/fase-17.md`, commit e **parar para revisão**.
