# Relatório da fase 10 — Lançamentos

- **Data:** 21/12/2026
- **Branch:** `fase/10-lancamentos`, criada a partir da `main` em `981d980` (fase 09 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 10 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Lançamentos** (`/lancamentos/`): single, EP e álbum com capa, data, UPC, distribuidora, participantes e notas; lista em cartões com filtros.
- **Tracklist:** adicionar por busca, arrastar para ordenar e remover, sem recarregar a página.
- **Status** planejado, agendado e lançado, com os requisitos de cada passo e mensagens claras.
- **Efeito nas etapas:** marcar como lançado leva as músicas à etapa "Lançada", com nota no histórico de cada uma.
- **Links por plataforma** e as seis plataformas iniciais, editáveis no Admin.
- **Permissões** vindas do perfil artístico, pela mesma API das composições.
- **Integrações:** busca global, lixeira, menu, cartão "Próximos lançamentos", aba no perfil artístico e "Presente em" na composição.

## Decisões do agente

- **DA-067:** a API de permissões aceita políticas de outros apps; ação extra `RELEASE_REVERT`.
- **DA-068:** o perfil artístico não muda depois da criação; participantes vêm dos perfis da própria pessoa.
- **DA-069:** o avanço das etapas pode ser parcial, com aviso das músicas que ficaram.
- **DA-070:** um passo de status por vez; desfazer não volta as etapas; os requisitos valem também ao editar.
- **DA-071:** o que acontece com os lançamentos quando o perfil ou a composição é excluído.
- **DA-072:** títulos das faixas visíveis a quem vê o disco, sem link para músicas sem acesso.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 285 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 1534 passed; Total coverage: 99%
```

O pytest rodou em seis partes paralelas, com a cobertura somada. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Contas: responsável pelo artista, membro e empresário. Foram 26 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| Criar EP com capa e participante | ok; UPC e capa inválidos são recusados |
| Agendar sem data e sem faixas | ok: mensagem clara nos dois casos |
| Montar com três músicas, arrastar, tirar e pôr de novo | ok: ordem mantida após recarregar |
| Links do Spotify e do YouTube Music | ok: abrem em nova aba; `javascript:` recusado |
| Marcar como lançado com data futura | ok: recusado |
| Marcar como lançado | ok: as três músicas em "Lançada", com nota no histórico |
| Entrar como empresário | ok: só leitura |
| Entrar como membro | ok: edita, não exclui nem desfaz; sem link para a música que não vê |
| Desfazer o lançamento, busca, aba do artista, lixeira | ok |
| Temas | ok por captura: detalhe e painel no escuro; lista, formulário e aba do artista no claro |

As duas primeiras tentativas pararam por problemas do próprio script (servidor ainda subindo e foco da janela simulada), não da aplicação. Os testes automáticos revelaram um defeito, já corrigido: a lista de lançamentos perdia a ordenação.

## Pendências, riscos e backlog

- Uma música incluída num disco **já lançado** não muda de etapa sozinha: o avanço acontece só no momento de marcar como lançado.
- Excluir definitivamente a última composição de um lançamento agendado ou lançado o deixa sem faixas.
- O UPC é conferido só pela quantidade de dígitos, como pede o plano; o dígito verificador não é calculado.
- Backlog: participantes de outras pessoas, links de artistas e composições, ordenar pelo teclado e capa em resolução original.
