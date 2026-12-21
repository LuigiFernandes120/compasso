# Relatório da fase 04 — Composições

- **Data:** 21/12/2026
- **Branch:** `fase/04-composicoes`, criada a partir de `fase/03-perfis` em `adc25ad`. As fases 02 e 03 ainda não foram integradas na `main`.
- **Último commit:** o commit final da fase (`docs: add phase 04 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Modelos** (`apps/compositions`): `Composition` (com lixeira), `Tag`, `Credit` e `LyricSection`, com os validadores de BPM, ISRC, tom e data. As 9 etapas ficam em `apps/workflow/stages.py`.
- **Permissões** (`apps/projects/permissions.py`): API definitiva e a matriz completa, com a regra provisória de que só quem criou é `owner`.
- **Lista** `/composicoes/`: filtros (texto, status, etapa, gênero, tag), ordenação, paginação e estado vazio.
- **Criar e editar**: formulário em seções, com sugestões de tags. **Detalhe**: abas por HTMX a partir de um registro (`compositions.tabs`).
- **Letra**: uma seção por vez, duplicar, remover, arrastar para reordenar e "Letra completa". **Créditos**: busca de participante e cadastro rápido.
- **Lixeira** `/lixeira/` (composições e perfis artísticos), **busca global** `/busca/`, cartão "Músicas em andamento" e Admin somente leitura.

### Correções em fases anteriores

- Participantes (fase 03): o botão "Excluir" não abria a confirmação, porque o `id` da modal saía vazio.
- Opções de participante (fase 03): a partir do id 1.000, o valor saía com ponto de milhar ("1.234").
- Assistente (fase 03): o atalho para criar composição voltaria ao próprio assistente (DA-038).

## Decisões do agente

- **DA-032:** `Composition` sem o campo `project` até a fase 07.
- **DA-033:** data de criação obrigatória (hoje por padrão), lista curta de idiomas, ISRC não único.
- **DA-034:** sugestões de tags só das composições visíveis à pessoa.
- **DA-035:** letra e créditos atualizam a data da composição; ordem inválida é recusada por inteiro.
- **DA-036:** cada aba tem URL própria.
- **DA-037:** exclusão definitiva exige digitar `EXCLUIR` e apaga a foto do perfil artístico.
- **DA-038:** o atalho do assistente conclui o primeiro acesso.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 211 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 607 passed; Total coverage: 99%
$ python manage.py check --deploy --settings=config.settings.prod
  → 1 aviso esperado: security.W021
```

O pytest rodou em três partes paralelas, com a cobertura somada no fim. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente com `runserver` e um script HTTP, com duas contas de teste num banco temporário.

| Passo | Resultado |
|---|---|
| Criar 3 composições com dados variados | ok |
| Filtros (status, tag) e ordenação (título, BPM) | ok |
| Letra com intro, verso, refrão e ponte; reordenar e recarregar | ok: a ordem se mantém; ordem incompleta → 400 |
| Creditar um participante cadastrado na hora | ok |
| Buscar palavra da letra com e sem acento ("manhã", "manha") | ok |
| Excluir e restaurar | ok: volta com letra, crédito e tags |
| Excluir definitivamente | ok: recusa sem a palavra `EXCLUIR` |
| Outra conta abre, exclui ou busca a composição | ok: 404, e nada na busca |
| JavaScript do arrastar | parcial: no Chrome sem interface, uma página isolada enviou a ordem certa com CSRF; o arraste com o mouse na tela real **a pessoa confirma** |
| Abas, modais e telas nos dois temas | **a pessoa confirma** |

## Pendências, riscos e backlog

- `fase/02-autenticacao` e `fase/03-perfis` precisam entrar na `main` antes desta branch, nessa ordem.
- A máquina Windows não tem banco permanente (ver `docs/ambiente.md`).
- Enviados ao backlog: reordenar a letra pelo teclado; busca na lista de perfis artísticos.
