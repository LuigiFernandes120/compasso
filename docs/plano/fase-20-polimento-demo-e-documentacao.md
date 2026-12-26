# Fase 20 — Polimento, dados de demonstração e documentação

**Branch:** `fase/20-polimento-demo-docs` · **Depende de:** fase 19 · **Tamanho:** L

## Objetivo
Deixar o projeto pronto para portfólio: dados de demonstração realistas, acabamento de interface, revisão de desempenho e segurança, documentação completa e checagem final de regressão.

## Leia antes
`docs/decisoes.md` (D-077), todos os relatórios `docs/relatorios/fase-*.md`, `docs/backlog.md`.

## Tarefas

- [x] **20.1 Comando `seed_demo`** (`apps/core/management/commands/seed_demo.py`):
  - **Só roda com `DEBUG=True`** (`CommandError` caso contrário). Idempotente; `--reset` remove tudo que foi criado por ele (identificado por e-mails `*@demo.compasso.test` e marcação nos registros).
  - Gerador determinístico (`random.Random(42)`), dados fictícios em pt-BR.
  - Cria: 4 usuários — `ana@demo.compasso.test` (artista e compositora), `bruno@demo.compasso.test` (produtor), `carla@demo.compasso.test` (empresária), `admin@demo.compasso.test` (staff/superusuário) — com senha de desenvolvimento **impressa no terminal** e documentada no README (nunca usar fora de ambiente local).
  - 2 perfis artísticos (um solo e uma banda), 1 vínculo de empresária com flags, 12 composições em etapas/status variados com letras em seções, créditos, tags, 2 projetos, papéis de acesso variados, versões, comentários e atividade, anexos **gerados localmente** (WAV de 1–3 s com `wave`/seno e PNG de capa com Pillow), 20+ tarefas (algumas vencidas e próximas do prazo), 3 lançamentos (um lançado, um agendado, um planejado), 12 meses de métricas em 3 plataformas, divisões autoral e fonograma com participantes (com e sem conta), receitas em BRL/USD com distribuições (algumas pagas), despesas e orçamento, notificações, 1 perfil público.
  - Termina imprimindo um resumo do que foi criado.
- [ ] **20.2 Acabamento de interface**:
  - Revisar **todas** as telas nos dois temas: contraste (AA), foco visível, `label`/`aria` nos campos e ícones, ordem de tabulação, títulos de página (`<title>`) e migalhas de pão (breadcrumbs) consistentes.
  - Estados vazios com orientação em cada lista; indicadores de carregamento HTMX; mensagens de sucesso/erro padronizadas; confirmações modais em toda ação destrutiva; favicon e logo.
  - Texto: revisar português (acentuação, concordância, tom), padronizar termos (“composição”, “lançamento”, “etapa”).
- [x] **20.3 Desempenho**: adicionar testes `django_assert_max_num_queries` nas telas principais (home, lista de composições, detalhe, painel, calendário, lista de tarefas, financeiro) com o banco semeado pelo `seed_demo` (ou factories equivalentes); corrigir N+1 e índices faltantes encontrados; registrar `EXPLAIN` das 3 consultas mais pesadas em `docs/desempenho.md`.
- [ ] **20.4 Segurança**: `docs/seguranca.md` com checklist e resultado — CSRF em todos os POST/HTMX; varredura IDOR (`tests/test_idor_sweep.py` com **todas** as rotas atuais); uploads (assinatura, tamanho, caminho); servir mídia só autenticada (e rotas públicas da fase 18); cabeçalhos (`X-Content-Type-Options`, `X-Frame-Options`/CSP básica compatível com HTMX), cookies de sessão/CSRF seguros em `prod`; `python manage.py check --deploy --settings=config.settings.prod` com **todos** os avisos explicados; validação de senha; limitação de login; dependências auditadas (`uv pip list --outdated` e `pip-audit` se disponível).
- [ ] **20.5 Documentação**:
  - `README.md` final: visão e funcionalidades, capturas de tela (20.6), stack, arquitetura resumida, como executar (bash e PowerShell), como popular com `seed_demo`, como rodar testes, estrutura de pastas, decisões principais, limitações conhecidas e roadmap.
  - `docs/arquitetura.md`: camadas (views → services → models/selectors), apps e dependências entre eles (diagrama Mermaid), fluxo de permissões, fluxo de uma requisição HTMX, estratégia de mídia e de exclusão lógica.
  - `docs/er.md`: diagrama ER em Mermaid **gerado** por `scripts/generate_er.py` (introspecção de `apps.get_models()`, sem dependências extras) e conferido contra `docs/modelo-de-dados.md`.
  - `docs/backlog.md`: consolidar itens futuros (forma de onda, cifras, cidades/países, comentários com marca de tempo no áudio, integrações reais com APIs, e-mail de notificações, 2FA, API REST + frontend separado, app móvel, deploy).
  - Docstrings nos módulos principais; remover código morto.
- [x] **20.6 Capturas de tela**: criar `docs/screenshots/LEIA-ME.md` com a lista de telas a capturar (nome do arquivo, URL, usuário demo, tema) e, **se Playwright estiver disponível**, `scripts/screenshots.py` que gera as imagens; caso contrário deixar a lista para a pessoa capturar manualmente. Não instalar Playwright sem registrar `DA-xxx`.
- [ ] **20.7 Regressão final**: rodar a suíte completa, `ruff`, `check`, `makemigrations --check`, conferir cobertura (≥ 70% global e foco nos módulos críticos: `projects.permissions`, `rights.allocation`, `rights.services`, `streaming.importing`, `workflow.services`, `compositions.diff/snapshots`, `compositions.uploads`), `migrate` do zero em banco vazio, `seed_demo --reset` e navegação completa pelo roteiro manual de **todas** as fases (checklist em `docs/roteiro-final.md`).
- [ ] **20.8 Fechamento**: atualizar `docs/decisoes.md` (seção K), criar tag local `v1.0.0` na branch de integração e `docs/relatorios/fase-20.md` com resumo geral do projeto (números: apps, models, testes, cobertura, linhas).

> **Fase pausada em 26/12/2026.** Falta:
>
> - 20.2: conferir as falhas abaixo e refazer a auditoria visual depois da mudança nas bordas dos campos.
> - 20.4: escrever `docs/seguranca.md` (código e testes prontos).
> - 20.5: README final, consolidar `docs/backlog.md` (itens das fases 18 e 19 caíram na tabela "Implementadas").
> - 20.7: `docs/roteiro-final.md`, `migrate` do zero e suíte completa de novo.
> - 20.8: decisões a partir da DA-148 (o código já cita DA-150, JIT desligado, e DA-153, Playwright fora das dependências), relatório e tag `v1.0.0`.
> - Falhas ainda não investigadas ao repetir os roteiros no navegador: confirmar importação (fase 12, três passos), leitura do gráfico (fase 13, o roteiro parou em 10 verificações) e passo "liberada" (fase 19). Podem ser do script, que não previa o novo diálogo e a CSP, ou do sistema. O roteiro da fase 17 não terminou.

## Critérios de aceite
- Em máquina limpa, seguindo só o README, a pessoa sobe banco, migra, popula com `seed_demo` e navega por todo o sistema logada como Ana.
- Nenhuma tela quebra ou fica ilegível em qualquer tema; checklist de acessibilidade atendido.
- Suíte verde, cobertura ≥ 70% e módulos críticos bem cobertos; `check --deploy` sem avisos não explicados.
- Documentação completa e consistente com o código.

## Testes obrigatórios
- `seed_demo`: roda duas vezes sem duplicar, `--reset` limpa, recusa com `DEBUG=False`, arquivos gerados são válidos para o validador da fase 05.
- Testes de desempenho (queries máximas) das telas listadas em 20.3.
- Varredura IDOR atualizada com todas as rotas.
- Teste de fumaça: com os dados demo, cada URL principal responde 200 para o usuário certo.

## Verificação
Definição de pronto + roteiro final completo.

## Roteiro de teste manual
`docs/roteiro-final.md` com um passo por funcionalidade, na ordem das fases, executado e assinalado (ok/falhou) no relatório final.

## Fora de escopo
Deploy, domínio, e-mail real, integrações reais.

## Ao terminar
Relatório final `docs/relatorios/fase-20.md`, commit e **parar para revisão**.
