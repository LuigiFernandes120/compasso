# Relatório da fase 13 — Painel de métricas e preparação para integrações

- **Data:** 26/12/2026
- **Branch:** `fase/13-dashboard`, criada a partir da `main` em `116117f` (fase 12 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 13 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Painel** (`/painel/`): total de streams, música mais reproduzida, crescimento de ouvintes e cinco gráficos (evolução, plataformas, lançamentos, músicas e artista).
- **Filtros** de período, granularidade, métrica, artista, lançamento, plataformas e músicas, sem recarregar a página e guardados na URL.
- **Gráficos** com cores próprias em cada tema, tabela alternativa e estado vazio com orientação. Um período sem registro interrompe a linha.
- **Exportação CSV** com os mesmos filtros.
- **Resumo de métricas** na página inicial e "Painel" no menu.
- **Interface de provedores**, com um provedor vazio por plataforma, o comando `sync_metrics` e o guia `docs/integracoes.md`. Nada acessa a rede.

## Decisões do agente

- **DA-088:** os gráficos de músicas mostram uma métrica por vez.
- **DA-089:** filtros de música e lançamento não mudam os números do artista na tela.
- **DA-090:** sem filtro, o gráfico de ouvintes mostra um artista só.
- **DA-091:** o crescimento compara só as plataformas presentes nas duas pontas.
- **DA-092:** comparação das 5 maiores músicas e dos 10 maiores lançamentos.
- **DA-093:** "Últimos N meses" inclui o mês corrente.
- **DA-094:** filtros não criam entradas no histórico do navegador.
- **DA-095:** provedor duplicado é recusado, a não ser com `replace=True`.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 324 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 1820 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 1820 testes coletados. O `pre-commit` também passou.

Um teste da fase 08 limitava a página inicial a 8 consultas. O limite passou a 9, porque o cartão de métricas acrescenta uma.

## Desempenho

- Com 80 mil registros (20 mil da pessoa), as consultas do painel levaram de 13 a 33 ms.
- O `EXPLAIN` da evolução mostra varredura sequencial, e não os índices da fase 11: a pessoa via 25% da tabela, e a condição de acesso combina músicas ou artistas. Não foi criado índice novo.
- Um teste com 20 mil registros confere que o número de consultas não cresce com os dados.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido), com 12 meses e 3 plataformas. Foram 23 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| Cinco gráficos com 12 meses; interrupção nos meses sem registro | ok |
| Mudar filtros sem recarregar; URL; recarregar a página; limpar | ok |
| Buscar música sem acento; combinar com plataforma | ok |
| Datas livres sem preencher; intervalo sem dados | ok: aviso; estado vazio nos cinco gráficos |
| Exportar CSV com filtros | ok pelo conteúdo do arquivo |
| Tabela alternativa | ok |
| Trocar o tema, com e sem animação | ok: cores desenhadas iguais às da paleta |
| Outra pessoa abre o painel | ok: não vê nada |
| Abrir o CSV no Excel ou LibreOffice | **não feito**: nenhum dos dois está instalado nesta máquina |

O roteiro e as capturas encontraram três defeitos, já corrigidos: barras e marcadores saíam nas cores padrão do Chart.js, ou nas do tema anterior depois da troca; as caixas de seleção ficavam coladas ao nome; o texto do filtro de métrica aparecia cortado.

## Pendências, riscos e backlog

- Falta abrir o CSV no Excel ou LibreOffice, na revisão.
- Não há testes automáticos de JavaScript no projeto: os gráficos só foram conferidos pelo roteiro.
- Backlog: cor fixa por música e escolha do artista do cartão de crescimento.
