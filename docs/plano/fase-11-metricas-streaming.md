# Fase 11 — Métricas de streaming (registro manual)

**Branch:** `fase/11-metricas-streaming` · **Depende de:** fase 10 · **Tamanho:** M

## Objetivo
Registrar manualmente as métricas por plataforma, para músicas e para o artista, em série temporal com valor **do período**, com as regras de unicidade que a importação (fase 12) e o dashboard (fase 13) vão reaproveitar.

## Leia antes
`docs/decisoes.md` (D-040 a D-043), `docs/modelo-de-dados.md` (`streaming`), `docs/permissoes.md` §5 (Métricas).

## Tarefas

- [x] **11.1 Modelos e migrations**: enum `MetricType` (com `level`: `track` ou `artist` e rótulo pt-BR), `MetricEntry`.
  - `CheckConstraint`: exatamente um alvo; tipo de métrica **compatível** com o alvo (`streams, views, likes, saves, shares` ↔ composição; `monthly_listeners, followers` ↔ perfil artístico).
  - Duas `UniqueConstraint` parciais conforme `docs/modelo-de-dados.md`.
  - Índices: `(platform, metric, period_start)` e `(composition, period_start)`, `(artist_profile, period_start)`.
  - `value` ≥ 0 (`PositiveBigIntegerField`).
- [x] **11.2 Normalização do período** (`streaming/periods.py`, função pura): `month` → dia 1; `week` → segunda-feira da semana; `day` → a data. Rejeitar períodos que **começam depois do fim do mês atual**. Helpers `period_end(start, granularity)` e `iter_periods(start, end, granularity)`.
- [x] **11.3 Serviços**: `set_metric(target, platform, metric, granularity, period_start, value, user, source="manual")` (upsert; retorna `created|updated|unchanged`), `delete_metric`, `set_metrics_bulk` (grade de métricas de um mesmo mês/plataforma, tudo ou nada). Permissões: `composition` → `EDIT` na composição; `artist_profile` → `owner` do perfil (ver `docs/permissoes.md` §5).
- [x] **11.4 Selectors** (`streaming/selectors.py`) — usados pelas fases 13 e 15: `series(target, metric, platform=None, granularity="month", start=None, end=None)` → lista `[(period_start, valor)]` **sem preencher lacunas**; `totals_by_platform`; `latest_value`; `entries_visible_to(user)` (respeita permissões: composição `VIEW`; perfil artístico → membro ou gerente com `can_view_metrics`).
- [x] **11.5 Aba “Métricas” da composição:**
  - **Entrada em grade:** escolher plataforma + mês (`input type="month"`) e preencher streams/views/curtidas/salvamentos/compartilhamentos de uma vez; campos vazios não gravam; ao reabrir o mesmo mês/plataforma os valores existentes aparecem para edição.
  - Tabela de histórico (mês × plataforma × métrica) com editar/excluir por linha e filtro por plataforma e intervalo.
  - Seletor de granularidade avançada (dia/semana) escondido em “Opções avançadas”.
- [x] **11.6 Aba “Métricas” do perfil artístico:** mesma ideia para ouvintes mensais e seguidores por plataforma.
- [x] **11.7 Bloco “Métricas” no detalhe do lançamento:** soma dos streams das faixas por plataforma no último mês disponível e link para o painel (fase 13). Somente leitura.
- [x] **11.8 Admin**: `Platform` e `MetricEntry` somente leitura (exceto `Platform.name/icon`).

## Critérios de aceite
- Lançar Spotify/março com 5 métricas de uma vez; reabrir mostra os valores; alterar um valor atualiza sem duplicar.
- Não é possível gravar `followers` numa composição nem `streams` num artista.
- Período futuro é recusado; valores negativos também.
- Quem só tem `viewer` vê as métricas, mas não edita (403).

## Testes obrigatórios
- Normalização de período (mês, semana com datas na virada de mês/ano, dia) e `period_end`.
- Constraints no banco: alvo duplo, métrica incompatível, duplicidade (usar `IntegrityError`).
- `set_metric`: criado/atualizado/inalterado; `set_metrics_bulk` atômico (um valor inválido desfaz todos).
- `series` sem preencher lacunas; ordenação; filtro de datas.
- Permissões por alvo, incluindo gerente com/sem `can_view_metrics`.
- `entries_visible_to` não vaza métricas de composições invisíveis (número fixo de queries).

## Verificação
Definição de pronto.

## Roteiro de teste manual
Registrar 3 meses para uma música em 2 plataformas e ouvintes/seguidores para o artista; editar um valor; tentar uma data futura.

## Fora de escopo
Importação (fase 12), gráficos (fase 13), cidades/países (backlog), integrações reais.

## Ao terminar
Relatório `docs/relatorios/fase-11.md`, commit e **parar para revisão**.
