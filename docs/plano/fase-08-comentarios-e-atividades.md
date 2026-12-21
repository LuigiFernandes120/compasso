# Fase 08 — Comentários e log de atividades

**Branch:** `fase/08-comentarios-atividades` · **Depende de:** fase 07 · **Tamanho:** M

## Objetivo
Permitir conversa dentro da composição (e, mais tarde, em tarefas e arquivos) e registrar quem fez o quê, de forma consultável e sem duplicar regras de negócio.

## Leia antes
`docs/decisoes.md` (D-026), `docs/modelo-de-dados.md` (`Comment`, `ActivityLog`), `docs/permissoes.md` §3.

## Tarefas

- [x] **08.1 Modelos e migrations**: `Comment` e `ActivityLog` em `apps/projects`.
  - `Comment.target_type` ∈ `composition|task|attachment`, validado em `services`; helper `resolve_target(target_type, target_id)` devolve o objeto e a composição dona (para checar permissão). `task` só passa a existir na fase 09 (a função já prevê o tipo; testes usam `composition` e `attachment`).
- [x] **08.2 Serviços de comentário**: `add_comment`, `edit_comment` (só o autor, marca `edited_at`), `delete_comment` (autor, ou owner/admin da composição). Texto simples, 1–2000 caracteres; **sem HTML** — renderizar com `linebreaks` + `urlize` (com `rel="nofollow noopener"` e `target="_blank"`), sempre escapado.
- [x] **08.3 UI de comentários** (componente reutilizável `templates/components/comments.html`): lista cronológica, formulário no fim (HTMX adiciona sem recarregar), editar/excluir inline, indicação “editado”. Aba **Comentários** na composição; botão de comentários por anexo (na aba Arquivos). Permissão: `COMMENT` (commenter+).
- [x] **08.4 Serviço de atividade** `log_activity(actor, verb, summary, composition=None, project=None, data=None)`. `summary` em pt-BR e curto (“Ana alterou a letra”). **Única** forma de escrever em `ActivityLog`.
- [x] **08.5 Retrofit de eventos** — chamar `log_activity` nos serviços existentes: composição criada/editada/excluída/restaurada; letra alterada; crédito adicionado/removido; anexo enviado/nova versão/excluído; versão criada/restaurada; membro adicionado/removido/papel alterado; convite aceito; composição adicionada/removida de projeto; comentário criado (resumo sem o texto completo). Não registrar leituras.
- [x] **08.6 Aba “Atividade”** na composição e **atividade do projeto** (agregada das composições visíveis): ordem decrescente, agrupamento por dia, filtro por tipo de evento e por pessoa, paginação. Ver somente com `VIEW`.
- [x] **08.7 Widget “Atividade recente”** na home (últimos 10 eventos das composições visíveis, uma consulta com `visible_to`).

## Critérios de aceite
- Comentar, editar e excluir funciona sem recarregar a página; HTML digitado aparece como texto.
- Viewer não consegue comentar (formulário oculto e POST direto retorna 403).
- Cada ação listada em 08.5 aparece na aba Atividade com ator e horário corretos.

## Testes obrigatórios
- Regras de edição/exclusão (autor × admin × outro membro × sem acesso).
- Escape/`urlize`: `<script>`, `javascript:` e links com `onclick` não executam; limite de tamanho; texto vazio recusado.
- `log_activity` chamado por cada serviço do retrofit (um teste por serviço, verificando verbo e `summary`).
- Permissões da aba Atividade e do agregado do projeto (não vaza composições invisíveis).
- Consulta da atividade com número fixo de queries.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Com duas contas, editar letra, subir arquivo, criar versão e comentar; conferir a ordem e o conteúdo da aba Atividade nas duas contas.

## Fora de escopo
Menções (@), comentário com marca de tempo no áudio (backlog), notificações de comentário (fase 17).

## Ao terminar
Relatório `docs/relatorios/fase-08.md`, commit e **parar para revisão**.
