# Fase 07 — Colaboração, projetos e permissões

**Branch:** `fase/07-colaboracao` · **Depende de:** fase 06 · **Tamanho:** XL (a mais crítica; revisar com cuidado)

## Objetivo
Substituir a regra provisória por permissões reais: papéis por composição e por projeto, convites por e-mail com token, gerenciamento de membros, transferência de propriedade e acesso de gerentes. Esta fase define quem pode ver e fazer o quê em todo o sistema.

## Leia antes
`docs/permissoes.md` (**inteiro**), `docs/decisoes.md` (D-012, D-013, D-015, D-019, D-027), `docs/modelo-de-dados.md` (`projects`).

## Tarefas

- [ ] **07.1 Modelos e migrations** (`apps/projects`): `Project` (🗑), `Membership` (com `CheckConstraint` “composição **xor** projeto” e `UniqueConstraint` por alvo+usuário), `Invitation`. Adicionar `Composition.project` (FK opcional, `SET_NULL`) em `compositions`. **Migration de dados:** para cada composição existente criar `Membership(role=owner, user=created_by)`.
- [ ] **07.2 Permissões definitivas** em `apps/projects/permissions.py` conforme `docs/permissoes.md` §2–§6:
  - `effective_role` = maior entre papel direto, papel no projeto e `viewer` via `ManagerLink` ativo com `can_view_compositions` (perfil artístico ligado à composição).
  - `can(user, action, obj)` com tabela de ações × papéis (constante única, também usada para gerar a tabela da documentação).
  - `require()` com 404 (sem visibilidade) × 403 (visível, sem permissão).
  - `Composition.objects.visible_to(user)` e `Project.objects.visible_to(user)` em **uma consulta** com `Exists` (sem N+1), excluindo itens na lixeira (exceto na lixeira do owner).
- [ ] **07.3 Retrofit.** Revisar **todas** as views e endpoints HTMX das fases 03–06 e trocar verificações provisórias por `require(...)` com a `Action` correta (letra, créditos, arquivos, versões, lixeira, mídia). Criar `docs/relatorios/fase-07-retrofit.md` listando cada endpoint e a ação aplicada.
- [ ] **07.4 Serviços** (`projects/services.py`): `add_member`, `change_role` (regras: owner único; admin não promove a admin nem altera owner), `remove_member`, `leave`, `transfer_ownership` (atômico; antigo owner vira `admin`), `invite`, `accept_invitation`, `decline_invitation`, `cancel_invitation`, `resend_invitation`.
- [ ] **07.5 Convites:**
  - Criar convite informando e-mail e papel (`admin|editor|commenter|viewer`); e-mail em texto e HTML com link `/convites/<token>/` (console em desenvolvimento); validade de 7 dias; um convite pendente por (alvo, e-mail).
  - Aceitar exige login com **o mesmo e-mail**; visitante sem conta é levado ao cadastro com e-mail pré-preenchido e bloqueado e volta ao convite; e-mail diferente → mensagem explicativa.
  - Status: `pending|accepted|declined|expired|cancelled`; expirar sob demanda (ao acessar) e por comando `expire_invitations`.
- [ ] **07.6 Telas:**
  - **Projetos** `/projetos/`: lista, criar, detalhe (composições do projeto, membros, atividade em fase 08), editar, lixeira; adicionar/remover composições (precisa `EDIT` na composição e `EDIT` no projeto).
  - **Aba/diálogo “Compartilhamento”** na composição e no projeto: membros com papel e origem (direto ou herdado do projeto), alterar papel, remover, convites pendentes (reenviar/cancelar), sair, transferir propriedade.
  - **“Compartilhadas comigo”** filtro na lista de composições; indicador do papel do usuário no cabeçalho da composição.
  - **Gerente:** área `/gerenciados/` com artistas vinculados e, por flag, lista somente leitura das composições dos artistas.
- [ ] **07.7 Busca e lixeira:** registrar `Project` na busca global e na lixeira; ajustar as consultas para papel efetivo.
- [ ] **07.8 Varredura de segurança (IDOR).** `tests/test_idor_sweep.py`: para cada rota de composição/arquivo/versão/projeto, com usuário **sem vínculo** (esperado 404), **viewer** (leitura 200, escrita 403) e **owner** (200). Lista das rotas mantida em uma tabela única e ampliada a cada fase.

## Critérios de aceite
- A matriz de `docs/permissoes.md` §3 vale em todas as telas e endpoints.
- Convidar uma pessoa **sem conta**: ela recebe o link, cria conta com o e-mail do convite e entra já com o papel combinado.
- Papel herdado do projeto aparece como “herdado” e não pode ser removido na composição.
- Transferir propriedade mantém exatamente um owner.
- Gerente com flag vê (somente leitura) as composições do artista; sem flag, não vê.

## Testes obrigatórios
- **Matriz completa** parametrizada (5 papéis × todas as `Action`) — fonte: a mesma constante da implementação **e** uma tabela literal no teste (para detectar mudança acidental).
- Herança por projeto, maior papel vence, composição fora do projeto.
- Gerente com/sem flags, vínculo revogado/pendente (não concede acesso).
- Restrições: owner único, admin não cria admin, não remove owner, `leave` do owner é recusado.
- Convite: ciclo completo, e-mail divergente, expirado, cancelado, reuso do token, duplicado.
- `visible_to`: número fixo de consultas (usar `django_assert_num_queries`) independentemente da quantidade de composições.
- Varredura IDOR descrita em 07.8.
- Retrofit: todas as views anteriores passam nos testes antigos adaptados.

## Verificação
Definição de pronto. Revisão extra: a pessoa deve ler `docs/relatorios/fase-07-retrofit.md`.

## Roteiro de teste manual
Com 3 contas (dono, editor, visualizador): compartilhar, tentar editar como visualizador, remover acesso, criar projeto, ver herança, transferir propriedade, testar convite para e-mail sem conta.

## Fora de escopo
Notificações do convite (fase 17), log de atividades (fase 08), direitos e financeiro (fases 14–16).

## Ao terminar
Relatório `docs/relatorios/fase-07.md`, commit e **parar para revisão**.
