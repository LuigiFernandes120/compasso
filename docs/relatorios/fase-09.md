# Relatório da fase 09 — Fluxo de produção e tarefas

- **Data:** 21/12/2026
- **Branch:** `fase/09-workflow-tarefas`, criada a partir da `main` em `6db1b6a` (fase 08 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 09 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Etapas:** barra com as 9 etapas no topo da composição, mudança com nota opcional e selo com ícone e cor em todas as listas.
- **Aba Fluxo:** histórico de mudanças e tempo em cada etapa, somando visitas repetidas.
- **Tarefas:** responsável, prazo, prioridade, etapa, comentários, sugestões de um clique e lixeira.
- **Lista e Kanban** com os mesmos filtros; a escolha é lembrada no navegador e a ordem dos cartões é gravada.
- **Minhas tarefas** (`/tarefas/`), agrupadas por composição, e os cartões "Minhas tarefas pendentes" e "Próximos prazos" no painel.
- **Atividade:** mudança de etapa e tarefa criada, atribuída e concluída.
- **Migration de dados** com a primeira entrada do histórico das composições existentes.
- **Varredura de acesso** ampliada para 68 combinações de rota e alvo.

## Decisões do agente

- **DA-061:** o histórico começa na criação da composição.
- **DA-062:** arrastar funciona com filtros ligados; um id fora da coluna recusa o movimento.
- **DA-063:** cartões que a pessoa não pode mover ficam travados; o 403 cobre telas desatualizadas.
- **DA-064:** quem perde o acesso continua como responsável até alguém trocar.
- **DA-065:** só o proprietário restaura tarefas da lixeira; editar e excluir tarefa não geram atividade.
- **DA-066:** "Próximos prazos" inclui tarefas de outras pessoas; o Kanban não é paginado.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 265 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 1420 passed; Total coverage: 99%
```

O pytest rodou em seis partes paralelas, com a cobertura somada. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Contas: proprietária, comentarista e leitor. Foram 23 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| Avançar para Mixagem com nota e voltar para Gravação | ok: histórico com as três entradas |
| Criar tarefa pelo modal e por sugestão | ok: erros ficam no modal; a sugestão usada fica desabilitada |
| Arrastar entre colunas e dentro da coluna; recarregar | ok: status e ordem mantidos |
| Entrar como responsável (comentarista) | ok: vê a tarefa em Minhas tarefas e no painel, e conclui a própria |
| Mover tarefa alheia | ok: o cartão não se move; forçando, o servidor responde 403, o cartão volta e a mensagem aparece |
| Comentar na tarefa | ok, sem fechar o modal |
| Entrar como leitor | ok: nenhum controle |
| Excluir tarefa e conferir a atividade | ok |
| Temas | ok por captura: Kanban nos dois; lista e painel no escuro; aba Fluxo e modal no claro |

O roteiro encontrou um defeito, já corrigido: o modal não fechava quando a resposta chegava antes do fim da animação de abertura.

## Pendências, riscos e backlog

- Nas composições antigas, o tempo da etapa atual conta desde a criação, porque não havia registro de mudanças.
- Uma tarefa concluída e reaberta gera um novo evento ao ser concluída de novo.
- Backlog: esconder tarefas concluídas há muito tempo e mover cartões pelo teclado.
- Avisos de prazo e de atribuição ficam para a fase 17.
