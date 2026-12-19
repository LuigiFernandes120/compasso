# Fase 03 — Perfis, perfis artísticos, participantes e onboarding

**Branch:** `fase/03-perfis` · **Depende de:** fase 02 · **Tamanho:** L

## Objetivo
Dar identidade às pessoas e aos artistas: perfil do usuário com funções, perfis artísticos (solo ou banda), vínculo com empresários, cadastro de participantes (pessoas sem conta) e o assistente de primeiro acesso.

## Leia antes
`docs/decisoes.md` (D-010, D-011, D-015, D-017, D-018, D-037), `docs/modelo-de-dados.md` (`profiles`), `docs/permissoes.md` §5.

## Tarefas

- [ ] **03.1 Modelos e migrations** (`apps/profiles`): `Profile`, `Genre`, `ArtistProfile` (🗑), `ArtistMember`, `ManagerLink`, `Participant`. `PlatformLink` fica para a fase 10 (depende de `Platform`).
  - `Profile` criado automaticamente por sinal `post_save` de `User` (e backfill na migration para usuários existentes).
  - `ArtistProfile.slug`: gerado de `stage_name` (`slugify`), único com sufixo numérico; palavras reservadas (`admin, a, api, conta, painel, midia, static, ...`) proibidas.
  - Restrições: exatamente um `owner` por `ArtistProfile` (validar em `services` + teste).
  - Migration de dados com a lista inicial de `Genre`: Rock, Pop, MPB, Samba, Pagode, Sertanejo, Forró, Funk, Rap/Hip-hop, Eletrônica, Reggae, Jazz, Blues, Gospel, Axé, Brega, Indie, Metal, Clássica, Lo-fi, Outros.
- [ ] **03.2 Onboarding** (`/bem-vindo/`, 3 passos):
  1. Escolher funções (checkboxes: artista, compositor, produtor, empresário; pelo menos uma).
  2. Criar perfil artístico (nome artístico, gêneros) — opcional (“Pular”).
  3. Primeiros passos (links para criar composição, convidar alguém, importar métricas — links aparecem conforme as telas existirem).
  Ao concluir marcar `User.onboarding_completed = True` (migration adicionando o campo em `accounts` se ainda não existir). `OnboardingMiddleware`: usuário logado com onboarding pendente é redirecionado ao assistente, exceto rotas de logout/estáticos/admin/saúde.
- [ ] **03.3 Perfil do usuário** (`/perfil/`): editar `display_name`, `bio`, `functions`, avatar (Pillow valida formato JPG/PNG/WebP, máx. 2 MB, redimensiona para 512 px de lado maior, remove metadados EXIF).
- [ ] **03.4 Perfis artísticos** (`/artistas/`): lista “meus perfis” (donos e membros), criar, editar (somente owner), detalhe com abas (Resumo ativo; Composições, Lançamentos, Métricas, Vínculos como “em breve” até suas fases), enviar para a lixeira (owner; usa o registro de lixeira da fase 01).
  - Membros: owner adiciona **usuário já cadastrado** pelo e-mail (se não existir, orientar a pessoa a criar conta); remover membro; sair do perfil (não-owner); transferir propriedade.
  - Foto do perfil artístico com as mesmas validações do avatar.
- [ ] **03.5 Vínculo com empresário (`ManagerLink`)** (`/artistas/<id>/vinculos/`):
  - Owner do perfil convida um usuário **pelo e-mail**; cria `ManagerLink(status=pending)`.
  - O gerente vê “Convites de vínculo” em `/vinculos/` e **aceita ou recusa**. Aceitar muda para `active`.
  - Owner edita as flags `can_view_compositions`, `can_view_metrics`, `can_view_finance` e pode **revogar** a qualquer momento (`revoked`). Registrar quem/quando.
  - Gerente vê a lista dos artistas que gerencia (somente leitura; o conteúdo aparece nas fases seguintes).
- [ ] **03.6 Participantes** (`/participantes/`): CRUD (nome, e-mail opcional), busca, **vincular a usuário** quando houver conta com o mesmo e-mail (sugerir, confirmação pelo criador). Endpoint HTMX `/participantes/buscar/?q=` devolve parcial para selects/autocomplete, reutilizado nas fases 04 e 14. Criar participante “na hora” via modal em formulários.
- [ ] **03.7 Serviço de imagens.** `core.media.image_view`: serve avatar/foto de perfil artístico **somente para usuários logados** (`/midia/imagem/<tipo>/<id>/`); cabeçalhos `Cache-Control: private` e `X-Content-Type-Options: nosniff`. A versão pública vem na fase 18.
- [ ] **03.8 Admin**: `Genre` editável (D-010), `ArtistProfile` e `Participant` somente leitura exceto campos de moderação (fase 18).
- [ ] **03.9 Provedor de busca.** Criar `profiles/search.py` com uma função que devolve perfis artísticos e participantes visíveis ao usuário para um termo. O registro dela na busca global (`core.search`) é feito na fase 04, quando o mecanismo passa a existir.

## Critérios de aceite
- Usuário novo é levado ao onboarding, conclui os 3 passos (ou pula o 2º) e cai na home; não volta ao onboarding depois.
- Perfil artístico com slug único; dois perfis com o mesmo nome ganham slugs diferentes.
- Convite de vínculo: criar → aceitar/recusar → editar flags → revogar, tudo refletido na tela do gerente e do artista.
- Avatar com arquivo não imagem (`.exe` renomeado para `.jpg`) é rejeitado.

## Testes obrigatórios
- Sinal cria `Profile`; backfill funciona.
- `ArtistProfile`: slug único, reservado, um único owner, soft delete e restauração.
- Permissões: só owner edita/transfere/convida gerente; membro não-owner recebe 403; não-membro recebe 404.
- `ManagerLink`: máquina de estados (`pending → active → revoked`, recusa), unicidade (artista, gerente) ativa, gerente não consegue editar flags.
- Participante: vínculo com usuário só com e-mail igual e confirmação.
- Upload de imagem: tipo falso, tamanho excedido, EXIF removido, redimensionamento.
- Middleware de onboarding: redireciona e permite rotas liberadas.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Criar duas contas (artista e gerente). Artista cria perfil artístico, convida o gerente; gerente aceita; artista altera flags e depois revoga. Criar participante e vincular à segunda conta.

## Fora de escopo
Perfil público (fase 18), permissões em composições (fases 04 e 07), notificações do convite (fase 17).

## Ao terminar
Relatório `docs/relatorios/fase-03.md`, commit e **parar para revisão**.
