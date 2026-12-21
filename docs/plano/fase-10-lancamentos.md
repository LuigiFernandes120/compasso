# Fase 10 — Lançamentos

**Branch:** `fase/10-lancamentos` · **Depende de:** fase 09 · **Tamanho:** M

## Objetivo
Gerenciar singles, EPs e álbuns: tracklist, capa, UPC, distribuidora, status e links por plataforma; marcar como lançado leva as músicas à etapa “Lançada”.

## Leia antes
`docs/decisoes.md` (D-046, D-040), `docs/modelo-de-dados.md` (`releases`, `PlatformLink`, `streaming.Platform`).

## Tarefas

- [x] **10.1 `Platform`** (app `streaming`): modelo + migration de dados com as 6 plataformas (`spotify, youtube_music, apple_music, deezer, amazon_music, soundcloud`) e ícone (classe Bootstrap Icons ou SVG local). Admin editável. (O restante do app `streaming` vem na fase 11.)
- [x] **10.2 Modelos e migrations**: `Release` (🗑), `ReleaseTrack`, e `PlatformLink` em `profiles` (alvo exatamente um entre perfil artístico, lançamento, composição — `CheckConstraint`; URL validada `http/https`, domínio livre).
- [x] **10.3 Permissões de lançamento** (`releases/permissions.py`, integrada à API do `projects.permissions` com `Action` próprias `RELEASE_VIEW|RELEASE_EDIT|RELEASE_DELETE`): ver/editar = membros do perfil artístico do lançamento (`owner` e `member`); excluir = `owner`; gerente com `can_view_compositions` vê em leitura. Faixas só podem ser adicionadas se o usuário tem pelo menos `VIEW` na composição. Se ele perder o acesso depois, a faixa permanece na tracklist.
- [x] **10.4 Serviços**: `create_release`, `update_release`, `set_tracklist` (ordem, sem duplicar composição, posições contínuas), `set_links`, `set_status`, `trash_release`.
  - Regras de status: `planned → scheduled` exige `release_date` e ao menos 1 faixa; `scheduled → released` exige `release_date` ≤ hoje (senão erro “data de lançamento no futuro”); voltar de `released` é permitido apenas ao `owner`.
  - **Ao ficar `released`:** para cada composição da tracklist, chamar `workflow.services.change_stage(..., to="released", note="Lançada em <título>")` **como o usuário atual**, ignorando as que já estão em “Lançada” e as sem permissão `CHANGE_STAGE` (listar no resultado, sem falhar a operação). Registrar `DA-xxx` sobre esse comportamento parcial.
  - `upc` validado (12 ou 13 dígitos) e normalizado.
- [x] **10.5 Telas** `/lancamentos/`: lista (cartões com capa; filtros por status, tipo, perfil artístico; calendário vem na fase 17), criar/editar, detalhe com **tracklist** (arrastar para ordenar, adicionar por busca de composição visível, remover), links por plataforma (um por plataforma), artistas participantes (feat.), notas, capa (validação de imagem como na fase 03, servida por `core.media.image_view`) e blocos reservados para Métricas (fase 11/13) e Financeiro (fase 16).
- [x] **10.6 Busca e lixeira**: registrar `Release` na busca global e na lixeira. Menu “Lançamentos”.
- [x] **10.7 Widget da home** “Próximos lançamentos” (status `planned|scheduled`, ordenados por data).
- [x] **10.8 Aba “Lançamentos”** no perfil artístico e, na composição, indicação “Presente em: …” (links para os lançamentos).

## Critérios de aceite
- Criar um EP com 3 faixas, reordenar, salvar; marcar como lançado muda a etapa das 3 músicas para “Lançada” e aparece no histórico de cada uma.
- Tentar “agendar” sem data ou sem faixas mostra erro claro.
- Faixa duplicada na mesma tracklist é recusada.
- Links por plataforma abrem em nova aba e só aceitam `http/https`.

## Testes obrigatórios
- Máquina de estados do status (permitidos e proibidos, incluindo reverter só o owner).
- `set_tracklist`: ordem, duplicata, remoção, posições contínuas; faixa sem permissão de `VIEW` recusada na adição.
- Efeito colateral em etapas (sucesso, parcial por permissão, já lançada) e entradas de histórico/atividade.
- Validação de UPC e de URL.
- Permissões (owner, member, não-membro 404, gerente leitura).
- Imagens: capa inválida recusada.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Montar um EP com músicas já cadastradas, adicionar links do Spotify e YouTube Music, marcar como lançado e conferir a etapa de cada música.

## Fora de escopo
Página pública (fase 18), métricas por lançamento (fases 11 e 13), receitas (fase 15), orçamento (fase 16).

## Ao terminar
Relatório `docs/relatorios/fase-10.md`, commit e **parar para revisão**.
