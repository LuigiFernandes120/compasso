# Fase 19 — Administração da plataforma e LGPD

**Branch:** `fase/19-admin-lgpd` · **Depende de:** fase 18 · **Tamanho:** M

## Objetivo
Personalizar o Django Admin para a pessoa que administra a plataforma (usuários, métricas gerais, moderação) e entregar os direitos básicos de privacidade: termos e política, exportar meus dados e excluir minha conta.

## Leia antes
`docs/decisoes.md` (D-010, D-078), `docs/permissoes.md` §1, `AGENTS.md` §4 (dados pessoais).

## Tarefas

- [ ] **19.1 Django Admin personalizado**:
  - Cabeçalho/título “Compasso — Administração”, tema coerente com a identidade (CSS leve em `static/admin/`).
  - **Página inicial com painel de métricas gerais** (via `index_template` + `each_context`): total de usuários (ativos, novos nos últimos 30 dias), composições, lançamentos, perfis públicos, tamanho total em `MEDIA_ROOT`, importações recentes, notificações não lidas. Consultas agregadas, uma por cartão, sem N+1.
  - **Usuários**: busca por e-mail/nome, filtros (ativo, staff, data de cadastro, funções), ações “desativar/reativar”, `last_login`, sem edição de senha pelo Admin (somente redefinição por e-mail).
  - **Conteúdo sensível somente leitura** no Admin (composições, letras, arquivos, direitos, receitas, despesas, comentários, notificações): `has_add/change/delete_permission = False` (exceção: lixeira/restauração de composição por superusuário, registrada em log).
  - **Editáveis**: `Genre`, `Platform`, moderação de `ArtistProfile` (fase 18), `User.is_active`.
  - `LogEntry` do Admin visível a superusuários.
- [ ] **19.2 Termos e privacidade**: páginas `/termos/` e `/privacidade/` em pt-BR dentro do layout, com aviso fixo de que o texto é **modelo acadêmico e não constitui aconselhamento jurídico**. Conteúdo cobre: dados coletados (e-mail, nome, conteúdo criado, arquivos, métricas, dados financeiros informados), finalidade, compartilhamento (apenas entre colaboradores e o que o usuário tornar público), retenção (lixeira 30 dias), direitos do titular (acesso, correção, exportação, exclusão), contato (placeholder). Links no rodapé e no cadastro.
- [ ] **19.3 Aceite de termos**: campo `User.terms_accepted_at` (migration; backfill com a data de cadastro dos usuários existentes), checkbox obrigatório no cadastro (fase 02 passa a exigir), registro de data e versão (`TERMS_VERSION` em settings).
- [ ] **19.4 Exportar meus dados** (`/conta/exportar/`): gera sob demanda um **ZIP** (em arquivo temporário, entregue via `FileResponse` e removido depois) contendo JSON legível (UTF-8) para: conta e perfil; perfis artísticos em que é membro; composições que **criou** (metadados, letra, versões, créditos, tags); tarefas atribuídas a ele; comentários que escreveu; lançamentos dos seus perfis; métricas dos seus alvos; divisões e distribuições de direitos em seu nome; despesas pessoais; notificações. Opção “incluir meus arquivos enviados” (desmarcada por padrão; limite de 500 MB — acima disso, sugerir exportar sem arquivos).
  - **Dados de outras pessoas** (e-mails, comentários de terceiros, finanças alheias) **não** entram; terceiros aparecem só pelo nome/papel quando indispensável.
  - Acesso protegido por **confirmação de senha** recente.
- [ ] **19.5 Excluir minha conta** (`/conta/excluir/`), em etapas:
  1. Verificação de pendências: para cada composição, projeto ou perfil artístico em que é **owner** e há **outros membros**, exigir **transferência** (UI com escolha do novo owner) ou saída explícita; itens em que é o único membro serão enviados para a lixeira e removidos definitivamente pelo purge em 30 dias.
  2. Confirmação com **senha** e digitação da palavra `EXCLUIR`.
  3. `services.delete_account(user)` em transação: remove memberships, `ArtistMember`, `ManagerLink`, convites pendentes, notificações e despesas pessoais; desvincula `Participant.user`; apaga avatar e fotos pessoais; **anonimiza** o registro de `User` (e-mail `removido-<id>@invalid.local`, nome “Usuário removido”, `is_active=False`, senha inutilizável) preservando a integridade de históricos (comentários, versões, atividades, distribuições) que pertencem a outras pessoas.
  4. Encerra a sessão e mostra página de confirmação; e-mail original fica livre para novo cadastro.
- [ ] **19.6 Documentação** `docs/lgpd.md`: tabela de dados × finalidade × retenção, o que a exportação contém, o que a exclusão apaga/anonimiza/preserva e por quê, limitações (projeto acadêmico, sem DPO).
- [ ] **19.7 Agendamento**: confirmar que `purge_trash`, `expire_invitations`, `purge_notifications` e `check_deadlines` estão em `docs/agendamento.md`.

## Critérios de aceite
- Administrador vê o painel de métricas gerais e não consegue editar o conteúdo dos usuários pelo Admin.
- Cadastro exige aceitar os termos; usuários antigos têm `terms_accepted_at` preenchido.
- O ZIP exportado abre, tem JSON válido e **não contém e-mails de terceiros**.
- Excluir a conta: bloqueada enquanto houver itens a transferir; depois da exclusão não é possível entrar, os dados pessoais somem e os registros alheios permanecem sem dados pessoais do usuário.

## Testes obrigatórios
- Permissões do Admin (modelos sensíveis sem add/change/delete); ações de usuário; contexto do painel com contagens exatas.
- Exportação: conteúdo esperado por seção, ausência de dados de terceiros (varrer o JSON por e-mails de outros usuários), confirmação de senha exigida, limite de tamanho com arquivos.
- Exclusão: bloqueios por pendência, transferência, caminho feliz (cada tabela afetada), anonimização, login impossível, e-mail reutilizável, sessão encerrada, históricos preservados, idempotência (segunda execução não falha).
- Aceite de termos no cadastro e backfill.
- Páginas de termos/privacidade renderizam e contêm o aviso.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Percorrer o Admin; exportar os dados de uma conta de demonstração e abrir o ZIP; excluir uma conta secundária (com e sem pendências).

## Fora de escopo
Registro de consentimentos de cookies (não há cookies de terceiros), DPO, relatório de impacto, tradução dos termos.

## Ao terminar
Relatório `docs/relatorios/fase-19.md`, commit e **parar para revisão**.
