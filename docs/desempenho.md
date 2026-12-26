# Desempenho

Medições da fase 20, na máquina descrita em [`ambiente.md`](ambiente.md). Os tempos são do servidor, sem o navegador, e servem para comparar; noutra máquina serão outros.

## Consultas por tela

Com os dados do `seed_demo`, nenhuma das 73 páginas conferidas passa de 17 consultas. `tests/test_performance.py` fixa um máximo para cada tela principal e confere que o número **não cresce** quando há mais composições e tarefas.

| Tela | Máximo no teste |
|---|---|
| Início | 13 |
| Lista de composições | 10 |
| Detalhe da composição (cinco abas) | 20 |
| Painel | 16 |
| Calendário | 8 |
| Minhas tarefas | 9 |
| Financeiro | 12 |

Nas páginas de composição, a consulta do papel do usuário se repete cinco vezes. É um custo fixo e pequeno, e um cache por requisição arriscaria mostrar um papel antigo logo depois de uma mudança; ficou como está.

## Teste de volume

Um banco temporário com cerca de 10 mil composições (2 mil da mesma pessoa), 200 mil atividades e 270 mil métricas. O que apareceu e foi corrigido:

| Problema | Antes | Depois | Correção |
|---|---|---|---|
| Atividade recente na página inicial | 222 ms | 4 ms | Índice por data (`projects_activity_recent`) e JIT desligado |
| Atividade de um projeto | 90 ms | 7 ms | Os ids das composições vão prontos para a consulta, em vez de um `JOIN` dentro do `OR`, e JIT desligado |
| Tela de excluir a conta | 2017 consultas | 11 | Membros e donos buscados em lote |
| Músicas mais ouvidas no painel | 160 ms | 115 ms | JIT desligado |

**JIT desligado (DA-150).** O PostgreSQL compila consultas que julga caras. Aqui ele errava a estimativa: gastava até 80 ms compilando uma consulta de 4 ms. A opção vai na conexão (`config/settings/base.py`), sem mudar o servidor.

## As três consultas mais pesadas

Planos com `EXPLAIN (ANALYZE)` no banco de volume, já com as correções, resumidos aos passos que contam.

### 1. Músicas mais ouvidas (painel): 115 ms

```
Limit (rows=1)
  -> Sort: sum(value) DESC
     -> GroupAggregate (rows=2004)
        -> Incremental Sort (rows=54132)
           -> Merge Join: metricentry.composition_id = composition.id
              -> Index Scan using streaming_metricentry_composition_id (rows=54132, 90 ms)
                   Filter: período, granularidade, métrica e composições visíveis
                   Rows Removed by Filter: 216300
```

Lê todas as métricas para somar as da pessoa. Um índice por data não ajudaria muito: quem tem 2 mil músicas precisa mesmo de um quinto da tabela. Com volumes reais desse tamanho, o caminho seria uma tabela de totais por mês.

### 2. Atividade de um projeto: 7 ms

```
Limit (rows=20)
  -> Sort: created_at DESC, id DESC
     -> Bitmap Heap Scan on projects_activitylog (rows=115)
        -> BitmapOr
           -> Bitmap Index Scan on projects_activity_proj        (project_id = ...)
           -> Bitmap Index Scan on projects_activitylog_composition_id (composition_id = ANY (...))
        Filter: só composições e projetos visíveis
```

Cada lado do `OR` usa o seu índice. Antes, a condição passava pela tabela de composições e obrigava a ler as 200 mil atividades.

### 3. Atividade recente (início): 4 ms

```
Limit (rows=10)
  -> Nested Loop
     -> Index Scan using projects_activity_recent (rows=10)
          Filter: composições e projetos visíveis
          Rows Removed by Filter: 61
          SubPlan: composições visíveis (Seq Scan, 3 ms)
```

O índice entrega as atividades da mais nova para a mais antiga, e a leitura para na décima visível.

## Limites conhecidos

- **Kanban:** não é paginado (DA-066). Com 6 mil tarefas de uma só pessoa, a tela leva 3,6 s.
- **Recebimentos:** com 30 mil pagamentos, cerca de 1,1 s.

São volumes irreais para uma pessoa; ficam registrados caso o uso mude.
