# Relatório da fase 11 — Métricas de streaming (registro manual)

- **Data:** 22/12/2026
- **Branch:** `fase/11-metricas-streaming`, criada a partir da `main` em `8f8c85a` (fase 10 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 11 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Modelo de métricas** com valor do período, tipo ligado ao alvo (música ou artista) e unicidade por período, garantidos pelo banco.
- **Períodos** normalizados (mês no dia 1, semana na segunda-feira) e recusa de períodos futuros.
- **Serviços** que gravam um valor ou a grade inteira (tudo ou nada) e informam se criaram, alteraram ou mantiveram.
- **Consultas** para as fases 13 e 15: série sem preencher lacunas, totais por plataforma, último valor e métricas visíveis ao usuário.
- **Aba Métricas** na composição e no perfil artístico: grade por plataforma e mês, opções de dia e semana, histórico com filtros, edição e exclusão.
- **Bloco Métricas** no lançamento, com os streams das faixas no último mês.
- **Admin:** plataformas com nome e ícone editáveis; métricas só para consulta.

## Decisões do agente

- **DA-073:** ações de métricas do perfil artístico na mesma API de permissões.
- **DA-074:** `set_metric` devolve também o registro e o valor anterior; `import_batch` fica para a fase 12.
- **DA-075:** o mês corrente é aceito inteiro; a semana pertence ao mês em que começa.
- **DA-076:** padrões da grade; campo vazio não apaga.
- **DA-077:** a aba do artista é só dos membros; o empresário lê pelo painel da fase 13.
- **DA-078:** o bloco do lançamento soma só as faixas visíveis.
- **DA-079:** abas da composição com rolagem horizontal.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 297 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 1623 passed; Total coverage: 99%
```

O pytest rodou em seis partes paralelas, com a cobertura somada. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Contas: proprietária, membro do artista e leitor (que também é empresário do artista). Foram 20 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| 3 meses de uma música no Spotify e no Deezer, 5 métricas de cada vez | ok |
| Reabrir Spotify/março e alterar um valor | ok: valores aparecem; 1 alterado, 4 iguais, sem duplicar |
| Mês futuro e valor negativo | ok: recusados, com o erro na grade |
| Semana pela opção avançada; editar e excluir pela linha | ok: gravada na segunda-feira |
| Ouvintes e seguidores do artista | ok |
| Bloco do lançamento | ok: soma do último mês por plataforma |
| Leitor e membro do artista | ok: veem sem editar; gravar à força dá 403 |
| Empresário na aba do artista | ok: 404 |
| Abas da composição | ok: uma linha, e a última aba ativa fica à vista |
| Temas | ok por captura: aba da composição nos dois; artista no claro; lançamento no escuro |

O roteiro encontrou três defeitos, já corrigidos: a barra de abas quebrava em duas linhas; trocar para "semana" sem data voltava a grade para "mês"; os campos de valor da grade saíam sem o estilo do Bootstrap. As demais falhas das primeiras rodadas eram do próprio script (cache do navegador e idioma inglês do Chrome sem janela).

## Pendências, riscos e backlog

- O Chrome em inglês recebe mensagens de validação em inglês, porque o `LocaleMiddleware` segue o navegador (já no backlog desde a fase 05).
- Backlog: métricas do artista na área do empresário, plataforma padrão da grade e indicação de mais abas à direita.
