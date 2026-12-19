# Fase 13 — Dashboard de métricas e preparação para integrações

**Branch:** `fase/13-dashboard` · **Depende de:** fase 12 · **Tamanho:** L

## Objetivo
Dashboard com gráficos (Chart.js) e filtros sobre as métricas que o usuário pode ver, exportação CSV, e a **interface de provedores** que permitirá integrações automáticas no futuro (sem implementar nenhuma).

## Leia antes
`docs/decisoes.md` (D-041 a D-045), fase 11 (`selectors.series`), `AGENTS.md` §9 (nada de integração real).

## Tarefas

- [ ] **13.1 Selectors de agregação** (`streaming/dashboard.py`), sempre partindo de `entries_visible_to(user)`:
  - `top_track(filters)` (música mais reproduzida no período por `streams`),
  - `listeners_growth(filters)` (variação de `monthly_listeners` entre o primeiro e o último ponto disponível, absoluta e %),
  - `streams_evolution(filters)` (série por granularidade escolhida),
  - `compare_releases(filters)` (total de streams por lançamento — soma das faixas),
  - `compare_tracks(filters, track_ids)` (séries para até 5 músicas),
  - `by_platform(filters)` (total por plataforma e métrica).
  Agregar com `values()/annotate(Sum)` no banco; **sem laços em Python sobre linhas**. Sem interpolar lacunas: ausência de dados aparece como ausência.
- [ ] **13.2 Filtros** (GET, formulário único `DashboardFilterForm`): período (últimos 3/6/12 meses ou intervalo personalizado), plataformas (múltipla), músicas (múltipla com busca), lançamento, perfil artístico, métrica, granularidade (mês padrão; dia/semana quando existirem dados). Validar intervalo; padrão = últimos 12 meses.
- [ ] **13.3 Páginas e endpoints JSON** (`/painel/`, `/painel/api/<grafico>/`): cartões de destaque (música mais reproduzida, crescimento de ouvintes, total de streams do período) e gráficos:
  1. Evolução de streams (linha).
  2. Desempenho por plataforma (barras).
  3. Comparação entre lançamentos (barras).
  4. Comparação entre músicas (linhas, até 5 selecionadas).
  5. Ouvintes mensais e seguidores do artista (linhas).
  Atualizar os gráficos por HTMX/`fetch` ao mudar filtros sem recarregar a página; estado dos filtros refletido na URL.
- [ ] **13.4 Chart.js integrado ao tema** (`static/js/charts.js`): paleta definida em variáveis CSS (violeta, menta e tons acessíveis), cores de eixo/grade que mudam no evento `themechange`, formatação numérica pt-BR, legendas e tooltips, **estado vazio** com texto orientando a registrar ou importar métricas, e **tabela acessível** alternativa (`<details>`) com os mesmos dados de cada gráfico.
- [ ] **13.5 Exportação CSV** `/painel/exportar/` com os mesmos filtros (colunas: alvo, tipo, plataforma, métrica, granularidade, período, valor), `;` + BOM UTF-8, proteção contra injeção de fórmula, nome de arquivo com data.
- [ ] **13.6 Widget “Resumo das métricas”** na home (total de streams do último mês disponível, variação vs. mês anterior, link para o painel); menu “Painel”.
- [ ] **13.7 Interface de provedores** (`apps/streaming/providers/`):
  - `base.py`: `MetricData` (dataclass), `StreamingProvider` (ABC: `slug`, `display_name`, `capabilities`, `is_configured()`, `fetch_metrics(target, start, end) -> Iterable[MetricData]`).
  - `registry.py`: `register`, `get_provider(slug)`, `all_providers()`.
  - `stub.py`: `NotImplementedProvider` para as 6 plataformas, `is_configured()` sempre `False`.
  - Comando `sync_metrics`: lista os provedores e termina com a mensagem “Nenhum provedor configurado”.
  - `docs/integracoes.md`: como criar um provedor, onde gravar credenciais (variáveis de ambiente), e a ressalva de que as APIs públicas das plataformas costumam **não expor streams por faixa** (isso fica nos painéis para artistas) e de que a disponibilidade precisa ser **verificada** na documentação oficial de cada plataforma antes de implementar.
- [ ] **13.8 Desempenho:** conferir `EXPLAIN` das consultas principais com os índices da fase 11; teste com 20 mil entradas semeadas em memória/fixture controlando o número de queries e garantindo tempo razoável (sem asserções frágeis de milissegundos).

## Critérios de aceite
- Com dados de 3 plataformas em 12 meses, todos os gráficos renderizam, respondem aos filtros e trocam de cor ao alternar o tema.
- Sem dados, cada gráfico mostra estado vazio útil.
- Exportar CSV respeita exatamente os filtros e abre corretamente no Excel (acentos e `;`).
- O painel **nunca** mostra dados de composições/perfis que o usuário não pode ver.

## Testes obrigatórios
- Cada selector com dados conhecidos (resultados exatos), lacunas sem interpolação, filtros combinados, granularidades.
- Crescimento de ouvintes com 0, 1 e N pontos (divisão por zero tratada).
- Permissões: usuário A não enxerga métricas de B; gerente com/sem `can_view_metrics`.
- Endpoints JSON: formato estável (contrato testado com `assert` sobre o esquema).
- CSV: escape, BOM, injeção de fórmula.
- Registro de provedores: registrar, duplicado recusado, stub não configurado, `sync_metrics` termina sem erro.
- Número de queries das páginas do painel fixo.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Percorrer todos os gráficos nos dois temas, aplicar e limpar filtros, exportar CSV, abrir com Excel/LibreOffice.

## Fora de escopo
Cidades/países, previsões, alertas automáticos, qualquer chamada de rede para APIs externas.

## Ao terminar
Relatório `docs/relatorios/fase-13.md`, commit e **parar para revisão**.
