# Relatório da fase 14 — Direitos autorais (divisão de participação)

- **Data:** 26/12/2026
- **Branch:** `fase/14-direitos`, criada a partir da `main` em `5aad2e3` (fase 13 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 14 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Divisões autoral e fonograma**, independentes, cada uma somando exatamente 100,00%, com data de início.
- **Ciclo completo**: rascunho, envio, aceite ou recusa, ativa e substituída. Depois de enviada, a divisão não muda: alterar é criar outra.
- **`split_for(composição, tipo, data)`**, que a fase 15 usará para saber qual divisão vale em cada período.
- **Aba "Direitos"** na composição: as divisões de hoje e o histórico, com respostas e eventos.
- **Formulário** com linhas dinâmicas, busca e cadastro rápido de participante e soma em tempo real.
- **"Meus direitos"** (`/direitos/`), onde cada titular vê e responde só a própria parte, mesmo sem papel na composição.
- **Admin** só de leitura e sugestão de convite para quem tem e-mail e não tem conta. Nenhum e-mail é enviado.

## Decisões do agente

- **DA-096: difere do texto da fase.** A unicidade por data vale separadamente para a divisão ativa e para a que aguarda aceite. Com uma restrição só, não daria para corrigir uma divisão ativa na mesma data.
- **DA-097: ação que a fase não pedia.** "Retirar envio" devolve a divisão ao rascunho; sem ela, um titular que não responde travaria aquela data.
- **DA-098:** os eventos de direitos na atividade só aparecem para editores ou acima.
- **DA-099:** a divisão aceita participantes já citados na música, mesmo cadastrados por colegas, sem mostrar o e-mail.
- **DA-100:** "Nova divisão" começa copiando a que vale hoje.
- **DA-101:** titular com conta desativada conta como sem conta.
- **DA-102:** rascunhos não aparecem em "Meus direitos".

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 334 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 1902 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 1902 testes coletados. O `pre-commit` também passou.

Testes de fases anteriores alterados: a lista de abas da composição, a do menu e a varredura de acesso ganharam os direitos.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido), com duas contas e participantes sem conta. Foram 24 verificações, todas ok na rodada final.

| Passo | Resultado |
|---|---|
| Autoral 50/30/20: somar, adicionar, buscar e remover linhas | ok |
| Enviar com 100,01% | ok: recusado com "sobram 0,01%", sem perder o que foi digitado |
| Fonograma 60/40, com participante cadastrado na hora | ok |
| Aceitar a autoral com as duas contas | ok: ativa no último aceite |
| Recusar o fonograma, reenviar e aceitar | ok: volta ao rascunho, com a recusa no histórico |
| Nova divisão autoral com data futura | ok: a de hoje continua valendo |
| Excluir rascunho | ok |

As capturas mostraram o nome duplicado nos eventos do histórico, já corrigido e coberto por teste.

## Pendências, riscos e backlog

- Com 11 abas, "Compartilhamento" fica fora da vista em 1366 px; a barra de abas rola para o lado.
- O JavaScript do formulário só foi conferido pelo roteiro; a soma é conferida de novo no servidor.
- Backlog: motivo opcional na recusa e agrupamento das abas.
- Há migrations novas em `projects` e `rights`: rode `python manage.py migrate` antes de revisar.
