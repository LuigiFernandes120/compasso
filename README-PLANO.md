# Plano de construção do Compasso (para o agente no VSCode)

Pacote completo para um agente construtor desenvolver, fase por fase, uma aplicação web em **Django + PostgreSQL** para gestão de produções musicais — da composição ao desempenho em streaming. Todas as suas respostas do questionário (99 perguntas) estão consolidadas em `docs/decisoes.md`.

## Conteúdo do pacote

| Arquivo | Para quê |
|---|---|
| `AGENTS.md` | Regras permanentes (stack, estrutura, convenções, Git, Definição de pronto, relatório). **O agente lê antes de cada fase.** |
| `CLAUDE.md` | Aponta para o `AGENTS.md` e traz notas para o Claude Code (e para Copilot/Cursor). |
| `docs/decisoes.md` | Todas as decisões (D-xxx), as decisões do plano para itens em aberto e o registro de decisões do agente (DA-xxx). |
| `docs/modelo-de-dados.md` | Contrato de modelos, campos, restrições e diagrama ER. |
| `docs/permissoes.md` | Papéis, matriz de permissões e API de autorização. |
| `docs/plano/fase-00 … fase-20` | Uma fase por arquivo: tarefas, critérios de aceite, testes, verificação e roteiro manual. |

## Como colocar no projeto

1. Crie a pasta do projeto e abra no VSCode.
2. Copie **todo o conteúdo** deste pacote para a raiz (`AGENTS.md`, `CLAUDE.md`, `README-PLANO.md`, pasta `docs/`).
3. Abra o agente (Claude Code) na raiz e use o **prompt de partida** abaixo.
4. Ao fim de cada fase o agente para e entrega `docs/relatorios/fase-NN.md`. Você revisa, faz o *push*/merge e libera a próxima.

## Prompt de partida (cole no agente)

```
Você é um desenvolvedor sênior Django/PostgreSQL. Leia AGENTS.md por inteiro,
depois docs/decisoes.md, docs/modelo-de-dados.md e docs/permissoes.md.
Em seguida execute SOMENTE a fase 00, em docs/plano/fase-00-ambiente-e-esqueleto.md,
seguindo as tarefas na ordem e marcando os itens concluídos no próprio arquivo.
Ao terminar, rode a Definição de pronto, escreva o relatório da fase
(docs/relatorios/fase-00.md), faça o commit na branch da fase e PARE para minha revisão.
Não faça push nem merge.
```

Para as fases seguintes, troque apenas o número/arquivo:

```
Revisei a fase anterior e ela foi integrada na main. Execute agora a fase NN
(docs/plano/fase-NN-....md) seguindo as mesmas regras do AGENTS.md.
```

## Fases (ordem acordada)

| Fase | Tema | Tam. |
|---|---|---|
| 00 | Ambiente e esqueleto (Docker, Django, CI) | M |
| 01 | Núcleo e layout (tema claro/escuro, lixeira, estáticos) | M |
| 02 | Autenticação | M |
| 03 | Perfis, perfis artísticos, participantes e onboarding | L |
| 04 | Composições (letra em seções, filtros, busca, lixeira) | L |
| 05 | Arquivos e player de áudio | L |
| 06 | Versionamento e comparação | M |
| 07 | Colaboração, projetos e permissões | XL |
| 08 | Comentários e log de atividades | M |
| 09 | Fluxo de produção e tarefas (Kanban) | L |
| 10 | Lançamentos | M |
| 11 | Métricas de streaming (manual) | M |
| 12 | Importação CSV/Excel | L |
| 13 | Dashboard e interface de provedores | L |
| 14 | Direitos autorais | L |
| 15 | Receitas, royalties e pagamentos | L |
| 16 | Financeiro geral | L |
| 17 | Notificações e calendário | L |
| 18 | Perfis públicos | M |
| 19 | Administração e LGPD | M |
| 20 | Polimento, dados demo e documentação | L |

**Marcos úteis para o portfólio:** após a fase 09 o sistema já é utilizável como gerenciador de produção; após a 13, como acompanhamento de desempenho; após a 16, cobre também direitos e finanças.

## Pontos para você acompanhar de perto

- **Fase 07** (permissões): é o coração do sistema. Leia `docs/relatorios/fase-07-retrofit.md`.
- **Fase 15** (royalties): confira os exemplos numéricos dos critérios de aceite.
- **Fase 05** (arquivos): teste a barra de tempo do player para confirmar o suporte a `Range`.

## Decisões que o plano tomou por você (altere antes de começar, se quiser)

- Nome **Compasso** (provisório) · Django **5.2 LTS** · fuso **America/Manaus**.
- Sistema operacional e Python serão detectados pelo agente na fase 00.
- Cidades/países **fora** do escopo inicial (não estavam entre as métricas escolhidas).
- Granularidade das métricas: mensal por padrão, com suporte a dia/semana no modelo.
- Instruções do agente em `AGENTS.md` + `CLAUDE.md` (Claude Code). Para outro agente, veja `CLAUDE.md`.
