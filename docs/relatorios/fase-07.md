# Relatório da fase 07 — Colaboração, projetos e permissões

- **Data:** 21/12/2026
- **Branch:** `fase/07-colaboracao`, criada a partir da `main` em `c04e2fc` (fase 06 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 07 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Modelos:** `Project` (com lixeira), `Membership`, `Invitation` e `Composition.project`. Uma migration de dados cria o proprietário das composições que já existiam.
- **Permissões definitivas:** maior papel entre o direto, o herdado do projeto e a leitura do empresário; as listas são filtradas numa única consulta.
- **Membros:** alterar papel, remover, sair e transferir propriedade, com trava contra mudanças simultâneas.
- **Convites** por e-mail com link de 7 dias, inclusive para quem ainda não tem conta.
- **Telas:** projetos, aba Compartilhamento, "Compartilhadas comigo", papel no cabeçalho e `/gerenciados/`.
- **Busca e lixeira** incluem projetos e seguem o papel, não mais quem criou.
- **Segurança:** varredura de 43 combinações de rota e alvo (`tests/test_idor_sweep.py`) e revisão em [fase-07-retrofit.md](fase-07-retrofit.md).

## Decisões do agente

- **DA-049 (difere do plano):** só o proprietário coloca uma composição num projeto. O plano pedia `EDIT`, mas isso deixaria um editor se tornar proprietário por meio de um projeto próprio.
- **DA-050:** projeto na lixeira não dá acesso herdado.
- **DA-051:** convites só pelo link do e-mail; aceitar nunca rebaixa um papel.
- **DA-052:** rotas de compartilhamento comuns aos dois alvos; e-mails só para quem gerencia membros.
- **DA-053:** participantes continuam restritos a quem os cadastrou.
- **DA-054:** a capa do projeto só é servida a quem vê o projeto.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 247 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 1164 passed; Total coverage: 99%
```

O pytest rodou em cinco partes paralelas, com a cobertura somada. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido).

| Passo | Resultado |
|---|---|
| Migrar um banco com dados da fase 06 | ok: a composição antiga ganhou a proprietária |
| Convidar editor e leitor; abrir os links do e-mail | ok: cada um entra com o papel combinado |
| Abrir o convite com outra conta | ok: explica o motivo e não oferece aceitar |
| Editar como leitor | ok: sem botões, e a tela de edição responde 403 |
| Remover o acesso do leitor | ok: a composição passa a responder 404 |
| Criar projeto, adicionar a composição e convidar | ok: papel "herdado", sem botão de remover na composição |
| Transferir a propriedade ao editor | ok: ele aparece como proprietário |
| Convidar um e-mail sem conta | ok: cadastro com e-mail fixo, primeiro acesso e chegada à composição com o papel |
| Telas do projeto e do compartilhamento | ok no tema escuro, por captura; o tema claro **a pessoa confirma** |

A área do empresário e a capa do projeto foram verificadas só pelos testes automatizados.

## Pendências, riscos e backlog

- **Herança e transferência:** quem é proprietário de um projeto tem papel de proprietário em todas as composições dele, inclusive nas de outras pessoas, como define `docs/permissoes.md` §4. Transferir uma composição não tira esse acesso; a tela avisa.
- Associar um artista a uma composição dá leitura aos empresários dele que tenham a flag. Está no backlog mostrá-los no painel.
- O cadastro não confirma o e-mail (backlog, DA-051).
