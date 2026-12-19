# Fase 12 — Importação de métricas (CSV/Excel)

**Branch:** `fase/12-importacao-metricas` · **Depende de:** fase 11 · **Tamanho:** L

## Objetivo
Importar métricas em lote a partir de CSV ou Excel (template próprio), com mapeamento de colunas, pré-visualização, relatório de erros por linha, aplicação atômica e **desfazer**.

## Leia antes
`docs/decisoes.md` (D-044), `docs/modelo-de-dados.md` (`ImportBatch`, `ImportRow`), fase 11 (serviços de métrica).

## Tarefas

- [ ] **12.1 Modelos e migrations**: `ImportBatch`, `ImportRow`. O arquivo original é guardado em `MEDIA_ROOT/imports/<batch_id>/` e servido por view autenticada (somente o dono do lote).
- [ ] **12.2 Template de importação** (download CSV `;` com BOM UTF-8 e XLSX) com as colunas:
  `tipo_alvo` (`musica|artista`), `alvo` (título da música ou nome artístico), `id_alvo` (opcional, desambigua), `plataforma` (slug ou nome), `metrica` (`streams, views, curtidas, salvamentos, compartilhamentos, ouvintes_mensais, seguidores`), `granularidade` (`dia|semana|mes`, padrão `mes`), `periodo_inicio` (`dd/mm/aaaa`, `aaaa-mm-dd` ou `mm/aaaa`), `valor` (inteiro; aceita `1.234` e `1234`). Incluir 3 linhas de exemplo e uma aba/linha de instruções.
- [ ] **12.3 Leitura de arquivos** (`streaming/importing/readers.py`):
  - CSV: detectar delimitador (`;`, `,`, tab) com `csv.Sniffer` + fallback; codificação `utf-8-sig` com fallback `latin-1`.
  - XLSX: primeira planilha, `openpyxl` em modo `read_only`/`data_only`; ignorar linhas vazias.
  - Limites: **5 MB** e **20.000 linhas**; acima disso, erro claro.
  - Sempre devolver linhas como dicionários de texto bruto (a conversão de tipos é do validador).
- [ ] **12.4 Mapeamento de colunas**: após o upload, se os cabeçalhos não forem exatamente os do template, mostrar tela de **mapeamento** (campo do sistema ← coluna do arquivo) com sugestões automáticas por sinônimos (`streams/reproduções/plays`, `mês/month/periodo`, etc.) e lembrar o mapeamento na sessão.
- [ ] **12.5 Validação** (`streaming/importing/validators.py`, funções puras): por linha produzir `ok`, `replaced` (já existe valor — guardar `previous_value`) ou `error` com mensagem em pt-BR.
  - Resolver o alvo **só entre itens em que o usuário pode editar métricas**; título comparado sem acento/caixa; mais de um resultado → erro “título ambíguo — use `id_alvo`”; nenhum → “não encontrado ou sem permissão”.
  - Plataforma desconhecida, métrica incompatível com o alvo, granularidade inválida, data inválida/futura, valor não inteiro ou negativo.
  - Linha repetida **no mesmo arquivo** para a mesma chave → erro “duplicada no arquivo” (a segunda).
- [ ] **12.6 Fluxo em passos**: (1) enviar arquivo → (2) mapear colunas, se preciso → (3) **pré-visualização**: contagens (ok / substituídas / erros), tabela com as primeiras 200 linhas filtrável por situação, aviso destacado das substituições, botão para baixar **relatório de erros** em CSV (com proteção contra injeção de fórmula: células iniciadas por `= + - @` recebem `'`) → (4) **confirmar** (aplica apenas as linhas `ok` e `replaced` em uma transação; erros são ignorados e permanecem listados) ou cancelar (apaga o lote em `previewed`).
- [ ] **12.7 Aplicação e desfazer**: `confirm_batch` usa `set_metric(source="import", import_batch=...)` e grava `ImportRow.entry`/`previous_value`. `undo_batch`: exclui as entradas criadas e **restaura** o valor anterior das substituídas; só uma vez; só se nenhuma entrada do lote foi editada manualmente depois (caso contrário, mostrar quais conflitam e recusar o desfazer inteiro).
- [ ] **12.8 Histórico** `/metricas/importacoes/`: lista dos lotes do usuário (data, arquivo, contagens, status), detalhe com linhas, baixar original, desfazer. Link no menu “Painel”/“Métricas”.
- [ ] **12.9 Segurança**: apenas CSV/XLSX; ignorar macros (`.xlsm` recusado); não executar fórmulas (ler valores); nome do arquivo sanitizado; lote visível apenas a quem importou.

## Critérios de aceite
- Importar o template preenchido com 50 linhas válidas e 5 inválidas mostra os 5 erros com número da linha e motivo; confirmar grava as 50.
- Reimportar o mesmo arquivo marca as 50 como “substituídas”, sem duplicar.
- Desfazer devolve o estado anterior (inclusive os valores substituídos).
- Planilha de outra estrutura é importada após o mapeamento.

## Testes obrigatórios
- Leitores: CSV com `;`, `,`, tab, BOM, `latin-1`; XLSX com linhas vazias e células numéricas/texto; limites de tamanho/linhas.
- Validadores: cada mensagem de erro; formatos de data; `1.234`/`1234`/`1,234`; título ambíguo com e sem `id_alvo`; alvo sem permissão; duplicidade no arquivo.
- Fluxo completo (cliente de teste): upload → preview → confirmar; cancelar apaga o lote; usuário diferente não acessa o lote (404).
- `confirm`/`undo`: contagens, restauração do valor anterior, recusa de desfazer com edição posterior, atomicidade (erro inesperado no meio não grava nada).
- Proteção contra injeção de fórmula no CSV de erros.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Baixar o template, preencher com músicas reais do ambiente, importar, conferir métricas, desfazer, reimportar com erros propositais.

## Fora de escopo
Formatos nativos de cada plataforma (backlog), importação de receitas (não prevista).

## Ao terminar
Relatório `docs/relatorios/fase-12.md`, commit e **parar para revisão**.
