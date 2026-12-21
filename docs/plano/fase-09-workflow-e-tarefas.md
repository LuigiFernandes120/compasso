# Fase 09 — Fluxo de produção e tarefas (Kanban)

**Branch:** `fase/09-workflow-tarefas` · **Depende de:** fase 08 · **Tamanho:** L

## Objetivo
Acompanhar em que etapa da produção cada música está (9 etapas, com histórico e tempo em cada uma) e organizar o trabalho em tarefas com responsável, prazo e prioridade, em lista e em Kanban.

## Leia antes
`docs/decisoes.md` (D-030, D-031, D-034), `docs/modelo-de-dados.md` (`workflow`), `docs/permissoes.md` §3.

## Tarefas

- [x] **09.1 Etapas** em `apps/workflow/stages.py` (já criado na fase 04): enum ordenado `idea, composition, pre_production, recording, editing, mixing, mastering, finished, released`, com rótulo pt-BR, ícone e cor de badge (funcionam nos dois temas).
- [x] **09.2 Modelos e migrations**: `StageChange`, `Task` (🗑). Registrar `Task` na lixeira. Migration de dados: criar `StageChange` inicial (`from=None`, `to=current_stage`) para composições existentes.
- [x] **09.3 Serviço de etapa** `change_stage(composition, to_stage, user, note="")`: permitido qualquer etapa → qualquer etapa (pular/voltar), **exceto** para a mesma; exige `CHANGE_STAGE`; cria `StageChange`, atualiza `current_stage`, registra atividade. Função `stage_durations(composition)` devolve o tempo em cada etapa (a etapa atual conta até agora; etapas revisitadas somam).
- [x] **09.4 Componente de etapa** no cabeçalho da composição: **stepper** com as 9 etapas (passada/atual/futura), clique abre modal com nota opcional; aba **“Fluxo”** (registrar no registro de abas) com o histórico (de → para, quem, quando, nota) e a tabela “tempo em cada etapa”.
- [x] **09.5 Tarefas — serviços**: `create_task`, `update_task`, `set_task_status` (define `completed_at` ao ir para `done`, limpa ao reabrir), `move_task` (status + posição), `assign_task` (**regra:** o responsável precisa ter papel `commenter` ou superior na composição), `trash_task`. `position` recalculada em transação para a coluna alvo.
- [x] **09.6 Telas de tarefas:**
  - Aba **“Tarefas”** da composição com alternância **Lista | Kanban** (preferência lembrada em `localStorage`).
  - **Lista:** colunas título, responsável, prazo (vencida em vermelho; hoje em destaque), prioridade, status, etapa; filtros por status, responsável, prioridade, etapa, vencidas.
  - **Kanban** (3 colunas: A fazer / Em andamento / Concluída): cartões arrastáveis (SortableJS) que chamam `/tarefas/<id>/mover/` via HTMX; falha de permissão desfaz o movimento visualmente e mostra a mensagem.
  - Criar/editar em modal (título, descrição, responsável, prazo, prioridade, etapa relacionada).
  - **Sugestões rápidas** (um clique adiciona): “Gravar vocal principal”, “Finalizar instrumental”, “Revisar letra”, “Realizar mixagem”, “Aprovar masterização”.
  - Comentários em tarefa: ativar `target_type="task"` na fase 08 (modal de tarefa mostra o componente de comentários).
- [x] **09.7 Minhas tarefas** `/tarefas/`: tarefas atribuídas ao usuário em composições visíveis, com os mesmos filtros e a alternância Lista/Kanban; agrupamento por composição.
- [x] **09.8 Widgets da home**: “Minhas tarefas pendentes” (até 5, ordenadas por prazo) e “Próximos prazos” (próximos 7 dias).
- [x] **09.9 Permissões:** criar/editar/excluir tarefas = `MANAGE_TASKS` (editor+); mudar o status **das próprias** tarefas = `UPDATE_OWN_TASK` (commenter+); mover cartão alheio sem `MANAGE_TASKS` = 403.
- [x] **09.10 Atividade:** `log_activity` em mudança de etapa, tarefa criada/atribuída/concluída.

## Critérios de aceite
- Mudar a etapa pelo stepper registra histórico; voltar de “Mixagem” para “Gravação” é permitido; “tempo em cada etapa” soma corretamente visitas repetidas.
- Arrastar cartões no Kanban persiste status e ordem após recarregar.
- Commenter conclui a **própria** tarefa, mas não a de outra pessoa; viewer não altera nada.
- Responsável sem acesso à composição é rejeitado na criação.

## Testes obrigatórios
- `change_stage`: qualquer→qualquer, mesma etapa recusada, permissões, histórico e atividade.
- `stage_durations` com relógio controlado (`time-machine`): etapa atual, etapas repetidas, composição sem mudanças.
- Tarefas: `completed_at` define/limpa; `position` contínua após mover/excluir; mover entre colunas; ordem inválida (ids de outra composição) → 400.
- Matriz de permissões de tarefa (viewer, commenter com tarefa própria/alheia, editor, admin, owner).
- Sugestões rápidas criam as tarefas certas sem duplicar se clicadas duas vezes seguidas (idempotência por título em aberto).
- Minhas tarefas não vaza tarefas de composições invisíveis.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Criar tarefas, arrastar entre colunas, atribuir a outra conta, entrar com ela e concluir a própria tarefa; avançar e voltar etapas e ver o histórico.

## Fora de escopo
Notificações de prazo/atribuição (fase 17), calendário (fase 17), etapa “lançada” automática (fase 10).

## Ao terminar
Relatório `docs/relatorios/fase-09.md`, commit e **parar para revisão**.
