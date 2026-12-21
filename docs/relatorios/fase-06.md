# Relatório da fase 06 — Versionamento da composição

- **Data:** 21/12/2026
- **Branch:** `fase/06-versionamento`, criada a partir da `main` em `e6ff46f` (fase 05 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 06 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Modelo** `CompositionVersion`, imutável, com número sequencial por composição.
- **Snapshot** (`snapshots.py`): metadados, créditos, seções e referência aos anexos.
- **Salvar versão:** nota obrigatória, recusa de versão idêntica e trava contra números repetidos.
- **Comparação** (`diff.py`): campos alterados, letra em duas colunas com as palavras destacadas, seções movidas, créditos e arquivos.
- **Restauração** atômica, com versão de segurança antes e versão do resultado depois.
- **Telas:** aba Versões, detalhe somente leitura, comparação e confirmação de restauração.
- **Correção de fase anterior:** a barra lateral ficava ilegível no tema claro em telas largas (o Bootstrap forçava fundo transparente).

## Decisões do agente

- **DA-044:** nomes guardados no snapshot só para exibição.
- **DA-045:** restaurar não muda a etapa de produção.
- **DA-046:** itens apagados definitivamente são pulados e avisados.
- **DA-047:** permissão da restauração de arquivos e limpeza do disco em caso de falha.
- **DA-048:** como as seções são pareadas na comparação.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 230 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 788 passed; Total coverage: 99%
```

O pytest rodou em três partes paralelas, com a cobertura somada. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido).

| Passo | Resultado |
|---|---|
| Salvar a v1 pela janela com nota | ok |
| Salvar de novo sem mudar nada | ok: "Nada mudou desde a versão 1" |
| Alterar letra e BPM e salvar a v2 | ok: resumo "BPM, letra" |
| Comparar v1 × v2 | ok: só o BPM na tabela; só as linhas alteradas marcadas; seção movida indicada |
| Alterar o BPM sem salvar e restaurar a v1 | ok: a segurança virou v3 e o resultado, v4; a v2 continua |
| Comparar v1 × estado atual depois de restaurar | ok: nenhuma diferença |
| Comparação nos temas claro e escuro | ok, conferido por captura de tela |

A restauração de arquivos foi verificada só pelos testes automatizados, não no navegador.

## Pendências, riscos e backlog

- Cada restauração de um arquivo que mudou grava uma cópia, que conta no espaço usado.
- Nada foi enviado ao backlog.
