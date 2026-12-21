# Fase 04 — Composições

**Branch:** `fase/04-composicoes` · **Depende de:** fase 03 · **Tamanho:** L

## Objetivo
Cadastro completo de composições (metadados, letra em seções, créditos, tags), listagem com filtros, lixeira geral e busca global. As permissões usam já a API definitiva, com regra **provisória** (somente o criador é `owner`) até a fase 07.

## Leia antes
`docs/decisoes.md` (D-019 a D-023, D-027, D-035), `docs/modelo-de-dados.md` (`compositions`), `docs/permissoes.md` §6.

## Tarefas

- [x] **04.1 Modelos e migrations** (`apps/compositions`): `Composition` (🗑), `Tag`, `Credit`, `LyricSection`. Campo `current_stage` com valor padrão `idea` (a etapa em si é regida pela fase 09; aqui apenas armazenar a string do enum — crie `apps/workflow/stages.py` com o enum e os rótulos, usado por ambos).
  - Validações: `bpm` 20–300; `isrc` com normalização (maiúsculas, sem hífens) e regex `^[A-Z]{2}[A-Z0-9]{3}\d{2}\d{5}$`; `key` entre as 24 opções (12 notas × maior/menor); `composed_on` não pode estar no futuro.
- [x] **04.2 API de permissões provisória** em `apps/projects/permissions.py`: enums `Role` e `Action`, `effective_role`, `can`, `require` exatamente como em `docs/permissoes.md` §6. Regra provisória: `created_by == user` ⇒ `owner`. `Composition.objects.visible_to(user)` implementado como `QuerySet` method. **Toda view desta fase usa `require`/`visible_to`.**
- [x] **04.3 Serviços** (`services.py`): `create_composition`, `update_composition`, `trash_composition`, `restore_composition`, `set_lyrics` (substitui seções preservando ordem), `add_credit`/`remove_credit`, `set_tags` (cria tags faltantes em minúsculas). Todos em `transaction.atomic`.
- [x] **04.4 Lista** `/composicoes/`: tabela/cartões com título, status, etapa, gênero, tags, BPM, tom, atualizada em; **filtros**: texto (título, tags, letra — `unaccent`), status, etapa, gênero, tag; **ordenação** (título, criação, atualização, BPM); **paginação** (20). Filtros via GET, preservados na paginação. Estado vazio com botão “Nova composição”.
- [x] **04.5 Criar/editar** (`/composicoes/nova/`, `/composicoes/<id>/editar/`): formulário em seções (Identificação; Musical: gênero, tom, BPM, idioma, explícita, ISRC; Notas e referências; Artistas/intérpretes — M2M de `ArtistProfile` dos quais o usuário é membro). Tags com entrada separada por vírgula e sugestões existentes.
- [x] **04.6 Detalhe** `/composicoes/<id>/` com **cabeçalho** (título, status, etapa, tags, ações) e **abas por HTMX**: Resumo (metadados + créditos), Letra. As demais abas (Arquivos, Versões, Tarefas, Direitos, Métricas, Comentários, Atividade) são registradas por um **registro de abas** `compositions.tabs` — cada fase seguinte registra a sua; aba sem implementação não aparece.
- [x] **04.7 Editor de letra** (aba Letra): lista de seções; adicionar (tipo + rótulo opcional), editar texto de **uma seção por vez** com `hx-post` (salva e devolve o cartão), remover com confirmação, **reordenar por arrastar** (SortableJS) enviando a ordem para `/composicoes/<id>/letra/ordem/`; duplicar seção (para refrões repetidos). Visualização “Letra completa” somente leitura (seções concatenadas com rótulos).
- [x] **04.8 Créditos**: na aba Resumo, adicionar crédito escolhendo **Participante** (busca HTMX da fase 03, com criação rápida) e função; remover crédito.
- [x] **04.9 Lixeira geral** `/lixeira/`: lista itens excluídos dos modelos registrados em `core.trash.registry` que o usuário **pode restaurar** (nesta fase: composições e perfis artísticos criados por ele), com “Restaurar” e “Excluir definitivamente” (confirmação forte). Registrar aqui `Composition`.
- [x] **04.10 Busca global**: `core.search` com **registro de provedores** (`register_provider(label, fn)`); view `/busca/?q=` agrupa resultados por tipo (composições, perfis artísticos, participantes; projetos, lançamentos entram nas fases 07 e 10), sempre respeitando `visible_to`; campo de busca do topo envia para essa URL; mínimo 2 caracteres; limite de 10 por grupo com “ver todos” quando existir.
- [x] **04.11 Widget da home** “Músicas em andamento” (status `in_progress`, 5 mais recentes) e item “Composições” no menu.
- [x] **04.12 Admin** de `Composition` somente leitura (suporte).

## Critérios de aceite
- Criar, editar, listar, filtrar, ordenar e paginar composições; resultados corretos com acentos (“coracao” encontra “Coração”).
- Editar a letra seção por seção, reordenar por arrastar e recarregar mantém a ordem.
- Excluir manda para a lixeira; restaurar devolve com letra, créditos e tags; usuário que não criou a composição recebe **404**.
- Busca global devolve apenas itens visíveis ao usuário.

## Testes obrigatórios
- Validadores (BPM limites 20/300, ISRC válido/ inválido com hífen, tom, data futura).
- `set_tags` normaliza e evita duplicatas; `set_lyrics` preserva ordem e `position` contínuo.
- Permissões provisórias: não-criador 404 em detalhe/edição/exclusão (e em endpoints HTMX de letra).
- Filtros combinados e ordenação; paginação preserva querystring.
- Reordenar com ordem inválida (ids de outra composição) → 400 sem alterar nada.
- Lixeira: excluir, restaurar, exclusão definitiva só pelo criador; `purge_trash` remove após 30 dias.
- Busca: acentos, mínimo de 2 caracteres, não vaza itens de outros usuários.
- Consulta da lista com `django_assert_max_num_queries` (sem N+1).

## Verificação
Definição de pronto.

## Roteiro de teste manual
Criar 3 composições com dados variados; testar filtros; escrever uma letra com intro, verso, refrão e ponte; reordenar; excluir e restaurar; buscar por palavra da letra com e sem acento.

## Fora de escopo
Arquivos (fase 05), versões (06), compartilhamento (07), etapa de workflow editável (09).

## Ao terminar
Relatório `docs/relatorios/fase-04.md`, commit e **parar para revisão**.
