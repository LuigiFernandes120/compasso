# AGENTS.md — Regras permanentes do projeto Compasso

> Leia este arquivo inteiro **antes de qualquer fase**. Ele vale para todas as fases.
> Documentos complementares: `docs/decisoes.md`, `docs/modelo-de-dados.md`, `docs/permissoes.md`, `docs/plano/fase-NN-*.md`.

## 1. O que é o projeto

**Compasso** (nome provisório, trocável) é uma aplicação web em Python/Django para artistas, compositores, produtores, empresários e gravadoras gerenciarem produções musicais: da composição ao desempenho em plataformas de streaming, passando por colaboração, fluxo de produção, lançamentos, direitos autorais, royalties e finanças.

- Natureza: **projeto acadêmico/portfólio** (qualidade de código, testes e documentação importam tanto quanto as funcionalidades).
- Equipe: uma pessoa. Nível de Django presumido: intermediário. Comente o código de forma **detalhada, explicando decisões** (o porquê, não o óbvio).
- Execução: **somente local** durante todo o desenvolvimento. Nada de deploy, nuvem ou serviços pagos.
- Plataformas: **desktop** (layout fluido do Bootstrap basta; não gastar tempo com mobile).

## 2. Stack (fixa — não trocar sem registrar decisão)

| Camada | Escolha |
|---|---|
| Linguagem | Python 3.12 ou superior (usar a versão instalada; registrar em `docs/ambiente.md`) |
| Framework | **Django 5.2 LTS** (`Django>=5.2,<5.3`). Não usar recursos exclusivos da série 6.x |
| Banco | **PostgreSQL 17** via Docker Compose (somente o banco); Django roda em venv na máquina |
| Driver | `psycopg[binary]` (v3) |
| Frontend | Django Templates + Bootstrap 5.3 + CSS próprio + **HTMX 2.x** (+ `django-htmx`). Sem SPA, sem Node, sem etapa de build |
| Gráficos | Chart.js 4.x |
| Arrastar e soltar | SortableJS (Kanban e reordenação de seções da letra) |
| Formulários | `django-crispy-forms` + `crispy-bootstrap5` |
| Configuração | `django-environ` + `.env` |
| Planilhas | `openpyxl` (xlsx) e `csv` da biblioteca padrão |
| Imagens | `Pillow` |
| Testes | `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `time-machine` (controlar relógio), `hypothesis` (testes de propriedade, a partir da fase 15) |
| Qualidade | `ruff` (lint + format) e `pre-commit` |
| Dependências | `uv` (preferido); se indisponível, `pip` + `venv` com `requirements/*.txt` |

Arquivos estáticos de terceiros (Bootstrap, Bootstrap Icons, HTMX, Chart.js, SortableJS) ficam **versionados em `static/vendor/`** com versões fixas (registrar versões exatas em `docs/ambiente.md`). Não usar CDN.

## 3. Estrutura do repositório

```
compasso/
├── AGENTS.md  CLAUDE.md  README.md  pyproject.toml  docker-compose.yml  .env.example
├── config/                  # projeto Django
│   ├── settings/{base,dev,prod,test}.py
│   ├── urls.py  wsgi.py  asgi.py
├── apps/
│   ├── core/            # abstratos (timestamps, soft delete), busca global, templatetags, utilitários
│   ├── accounts/        # User customizado (login por e-mail), autenticação, onboarding
│   ├── profiles/        # Profile, ArtistProfile, ManagerLink, Participant, Genre
│   ├── projects/        # Project (coleção), Membership, Invitation, Comment, ActivityLog, permissões
│   ├── compositions/    # Composition, letra, versões, arquivos
│   ├── workflow/        # etapas, histórico de etapas, tarefas, Kanban
│   ├── releases/        # lançamentos, faixas, links de plataformas
│   ├── streaming/       # métricas, importação, dashboard, interface de provedores
│   ├── rights/          # divisão de direitos, receitas, royalties, pagamentos
│   ├── finance/         # despesas, orçamento, relatórios
│   └── notifications/   # notificações, calendário, comandos agendados
├── templates/   static/   static/vendor/   media/ (fora do git)   docs/
└── tests/ (apenas testes transversais; testes de cada app ficam em apps/<app>/tests/)
```

Cada app: `models.py`, `services.py` (regras de negócio que **escrevem**), `selectors.py` (consultas que **leem**, quando úteis), `forms.py`, `views.py`, `urls.py`, `admin.py`, `templates/<app>/`, `tests/`.

## 4. Convenções de código

- **Idiomas:** código, nomes de models/campos/funções/branches/commits em **inglês**; textos de interface, mensagens e documentação em **pt-BR**. Textos de interface usam `gettext_lazy` (`_()`), com `LANGUAGE_CODE = "pt-br"`.
- **URLs:** caminhos em português (`/musicas/`, `/tarefas/`), nomes de URL em inglês e com namespace (`compositions:detail`).
- **Views finas:** validação e orquestração na view; regra de negócio em `services.py`; escrita em transação (`transaction.atomic`).
- **Permissões:** nunca verificar papel “na mão” em views. Usar sempre `apps.projects.permissions` (ver `docs/permissoes.md`). Objeto que o usuário não pode ver → **404**; visível mas sem permissão para a ação → **403**.
- **Dinheiro:** `DecimalField(max_digits=14, decimal_places=2)`. Percentuais: `DecimalField(max_digits=5, decimal_places=2)`. **Nunca `float`**. Arredondamento de divisões pelo método do maior resto (ver fase 15).
- **Exclusão:** exclusão lógica (lixeira, 30 dias) nos modelos listados em `docs/modelo-de-dados.md`.
- **Tempo:** `USE_TZ = True`; fuso padrão `America/Manaus` (variável `TIME_ZONE` no `.env`).
- **Consultas:** evitar N+1 (`select_related`/`prefetch_related`); em listas, paginar (20 itens).
- **Templates:** `base.html` único; parciais HTMX em `templates/<app>/partials/`; CSRF em requisições HTMX via `hx-headers` no `<body>`.
- **Tema:** claro/escuro com `data-bs-theme`, alternância no topo, preferência em `localStorage`, padrão = preferência do sistema.
- **Identidade visual:** violeta (`#7C5CFF`) como primária, azul-marinho profundo (`#0F1226`) para superfícies escuras, menta (`#2DD4BF`) como destaque. Definir como variáveis CSS em `static/css/app.css` sobre o Bootstrap.
- **Segurança:** nada de segredos no git; `DEBUG=False` em `prod`; validação de upload por extensão **e** assinatura do arquivo; arquivos de mídia **nunca** servidos por URL pública.
- **Dados pessoais (LGPD):** não coletar CPF nem documentos. Participantes sem conta: apenas nome e e-mail opcional.

## 5. Git

- Repositório local, branch `main` protegida na prática: **nunca commitar direto na `main`**.
- Uma branch por fase: `fase/NN-slug` (exatamente como está no cabeçalho do arquivo da fase).
- Commits pequenos e frequentes, em inglês, no formato `tipo(escopo): resumo` (`feat(compositions): add lyric sections`). Tipos: `feat`, `fix`, `test`, `refactor`, `docs`, `chore`.
- Ao fim da fase: o agente **faz o commit final** na branch da fase. O agente **não faz push e não faz merge na `main`** — isso é da pessoa, após a revisão.
- Nunca reescrever histórico, nunca `git reset --hard` ou `git clean -fd` sem pedir.

## 6. Como trabalhar cada fase

1. Ler `AGENTS.md`, `docs/decisoes.md` e o arquivo da fase. Ler também os trechos citados de `docs/modelo-de-dados.md` e `docs/permissoes.md`.
2. Conferir os pré-requisitos (a fase anterior está concluída e a `main` contém seu merge, ou a branch anterior está checada).
3. Criar a branch da fase.
4. Executar as tarefas **na ordem**, marcando `- [x]` no próprio arquivo da fase. Escrever os testes junto com o código, não depois.
5. Rodar a **Definição de pronto** (seção 7).
6. Escrever o **relatório de fase** (seção 8) em `docs/relatorios/fase-NN.md`, commitar e **parar para revisão**.

**Ambiguidade:** se algo não estiver especificado, **não pare**. Escolha a opção mais simples e coerente com `docs/decisoes.md`, e registre em `docs/decisoes.md` na seção “Decisões do agente”, com o formato `DA-NNN | fase | decisão | motivo`. Pare e pergunte apenas se a decisão contradiz uma decisão já registrada, exige gastar dinheiro/serviço externo, ou apagar dados.

**Escopo:** implementar somente o que a fase pede. Ideias extras vão para `docs/backlog.md`, não para o código.

## 7. Definição de pronto (vale para toda fase)

Todos os comandos abaixo devem passar sem erro:

```bash
ruff check .
ruff format --check .
python manage.py check
python manage.py makemigrations --check --dry-run
pytest --cov=apps --cov-fail-under=70
```

Além disso:
- Todo critério de aceite da fase atendido e todo teste obrigatório escrito.
- Nenhum `TODO`/`print` de depuração esquecido; nenhuma migration manual desnecessária.
- Migrations geradas e commitadas; nunca editar uma migration já commitada de fase anterior (criar uma nova).
- Roteiro de teste manual da fase executado (o agente descreve o resultado; a pessoa confirma na revisão).

**Meta de cobertura:** 70% global, com foco em regras críticas: permissões, divisão de direitos, cálculo de royalties, importação de métricas e transições de workflow. Para esses módulos, escrever testes de unidade **e** de caso-limite.

## 8. Relatório de fase (`docs/relatorios/fase-NN.md`)

```
# Relatório da fase NN — título
- Data / branch / último commit
- O que foi entregue (3 a 8 linhas)
- Decisões do agente (DA-xxx) tomadas na fase
- Resultado da Definição de pronto (saída resumida dos comandos)
- Resultado do roteiro manual (passo → ok/falhou)
- Pendências, riscos e itens enviados ao backlog
```

## 9. Proibições

- Não instalar dependências fora das listadas sem registrar `DA-xxx` com justificativa.
- Não usar `float` para dinheiro ou percentual, `eval`/`exec`, SQL bruto sem parâmetros, nem desabilitar CSRF.
- Não servir `MEDIA_ROOT` por URL estática, nem em desenvolvimento.
- Não commitar `.env`, `media/`, `*.sqlite3`, dumps de banco ou arquivos de áudio.
- Não implementar integrações reais com APIs de streaming (fase 13 prepara apenas a interface).
- Não fazer deploy, não criar GitHub Actions que publiquem nada.
