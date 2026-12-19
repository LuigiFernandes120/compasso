# Fase 00 — Ambiente e esqueleto do projeto

**Branch:** `fase/00-ambiente-esqueleto` · **Depende de:** nada · **Tamanho:** M

## Objetivo
Ter o projeto Django rodando localmente com PostgreSQL em Docker, usuário customizado já criado antes da primeira migration, estrutura dos 11 apps, qualidade automatizada (ruff, pytest, pre-commit, CI) e uma página de saúde funcionando.

## Leia antes
`AGENTS.md` (inteiro), `docs/decisoes.md` (D-070 a D-076, D-091, D-092), `docs/modelo-de-dados.md` (seção `accounts`).

## Tarefas

- [x] **00.1 Detectar o ambiente.** Executar e registrar a saída em `docs/ambiente.md`: sistema operacional, `python --version`, `git --version`, `docker --version`, `docker compose version`, `uv --version`. Regras:
  - Python < 3.12 → **parar** e pedir à pessoa para instalar 3.12+.
  - Docker ausente → registrar `DA-001` e orientar instalação do PostgreSQL 17 nativo (mesmas variáveis do `.env`); se nenhum dos dois existir, parar e pedir.
  - `uv` ausente → usar `python -m venv .venv` + `pip` e manter `requirements/base.txt`, `requirements/dev.txt` gerados a partir do `pyproject.toml`.
- [ ] **00.2 Git.** `git init`, branch `main`, `.gitignore` (Python, `.venv/`, `.env`, `media/`, `*.sqlite3`, `.coverage`, `.pytest_cache/`, `.ruff_cache/`, `staticfiles/`, `.idea/`, `.vscode/*` exceto `settings.json` se existir). Commit inicial só com `AGENTS.md`, `CLAUDE.md` e `docs/`. Depois criar a branch da fase.
- [ ] **00.3 Dependências (`pyproject.toml`).**
  - Runtime: `Django>=5.2,<5.3`, `psycopg[binary]`, `django-environ`, `django-htmx`, `django-crispy-forms`, `crispy-bootstrap5`, `Pillow`, `openpyxl`.
  - Dev: `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `time-machine`, `ruff`, `pre-commit` (`hypothesis` entra na fase 15).
  - Instalar com `uv sync` (ou pip). Gerar lockfile (`uv.lock`) e commitar.
- [ ] **00.4 Banco com Docker.** `docker-compose.yml` com serviço `db` (`postgres:17`), volume nomeado `compasso_pgdata`, porta `5432` (parametrizável), `healthcheck` com `pg_isready`, credenciais vindas do `.env`. `.env.example` com: `DJANGO_SETTINGS_MODULE=config.settings.dev`, `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL`, `TIME_ZONE=America/Manaus`, `MEDIA_ROOT`, `EMAIL_BACKEND`, `POSTGRES_DB/USER/PASSWORD`. Copiar para `.env` (não commitado) com `SECRET_KEY` gerada.
- [ ] **00.5 Projeto Django.** `django-admin startproject config .`; transformar `settings.py` em pacote `config/settings/{base,dev,prod,test}.py`:
  - `base`: `INSTALLED_APPS` (incluindo `django.contrib.postgres`, `django_htmx`, `crispy_forms`, `crispy_bootstrap5` e os 11 apps `apps.*`), `AUTH_USER_MODEL = "accounts.User"`, `LANGUAGE_CODE = "pt-br"`, `TIME_ZONE` do `.env`, `USE_TZ = True`, `USE_THOUSAND_SEPARATOR`, `LOCALE_PATHS`, `STATICFILES_DIRS = [BASE_DIR / "static"]`, `STATIC_ROOT`, `MEDIA_ROOT` do `.env` (padrão: pasta **irmã** do repositório `../compasso_media`), `DEFAULT_AUTO_FIELD = BigAutoField`, `CRISPY_TEMPLATE_PACK = "bootstrap5"`, `DJANGO_HTMX` middleware, `LOGIN_URL`, `LOGIN_REDIRECT_URL = "/"`, logging básico em console.
  - `dev`: `DEBUG=True`, e-mail em console.
  - `prod`: `DEBUG=False`, cookies seguros, `SECURE_*`, e-mail via variáveis (nunca usado nesta entrega, mas deve passar em `check --deploy` com avisos documentados).
  - `test`: hasher de senha rápido (`MD5PasswordHasher`), `MEDIA_ROOT` temporário, e-mail em memória.
- [ ] **00.6 Criar os 11 apps** em `apps/` (`core, accounts, profiles, projects, compositions, workflow, releases, streaming, rights, finance, notifications`) com `AppConfig.name = "apps.<nome>"`, `__init__.py` e pastas `tests/`. Não criar models além do `User`.
- [ ] **00.7 `accounts.User`** conforme `docs/modelo-de-dados.md`: `AbstractBaseUser + PermissionsMixin`, e-mail único **case-insensitive** (`UniqueConstraint(Lower("email"))`), `UserManager`, `normalize_email`, `__str__`. Registrar no Admin com `UserAdmin` adaptado (sem `username`). Gerar `0001_initial` e rodar `migrate`.
- [ ] **00.8 Testes.** `pyproject.toml` com `[tool.pytest.ini_options]` (`DJANGO_SETTINGS_MODULE=config.settings.test`, `python_files`, `addopts = "-ra --strict-markers"`), `conftest.py` na raiz com fixtures `user`, `other_user`, `auth_client`, e `apps/accounts/tests/factories.py` com `UserFactory`.
- [ ] **00.9 Ruff e pre-commit.** `[tool.ruff]` com `line-length = 100`, `target-version` conforme Python, regras `E,F,I,B,UP,DJ,SIM`, `exclude` para migrations em `E501`. `.pre-commit-config.yaml` com `ruff` e `ruff-format` + hooks básicos (`end-of-file-fixer`, `trailing-whitespace`, `check-yaml`). Rodar `pre-commit install` e `pre-commit run --all-files`.
- [ ] **00.10 CI.** `.github/workflows/ci.yml`: em `push` e `pull_request`; serviço `postgres:17`; passos: checkout, Python, instalar dependências, `ruff check`, `ruff format --check`, `manage.py check`, `makemigrations --check --dry-run`, `pytest --cov=apps --cov-fail-under=70`. Não publicar nada.
- [ ] **00.11 Página de saúde e home mínima.** `GET /` mostra “Compasso” (template simples). `GET /saude/` devolve JSON `{"status": "ok", "database": "ok"}` e **503** se o banco falhar (executa `SELECT 1`). Sem autenticação.
- [ ] **00.12 README inicial** com: pré-requisitos, passo a passo (`cp .env.example .env`, `docker compose up -d db`, instalar, `migrate`, `createsuperuser`, `runserver`), comandos de qualidade e como rodar os testes (bash e PowerShell quando diferirem).

## Critérios de aceite
- `docker compose up -d db` sobe o banco saudável; `python manage.py runserver` abre `/` e `/saude/` com `database: ok`.
- `python manage.py createsuperuser` pede **e-mail** (não username) e o login no Admin funciona.
- Pre-commit instalado; CI definido; `pytest` verde.
- Todos os 11 apps existem e carregam sem erro; nenhum model além de `User`.
- `docs/ambiente.md` registra versões reais usadas.

## Testes obrigatórios
- `UserManager`: cria usuário e superusuário; e-mail normalizado; e-mail duplicado com caixa diferente (`A@x.com` × `a@x.com`) falha; senha vazia/ausente tratada.
- `/saude/` retorna 200 com banco ativo; teste simulando falha de banco retorna 503.
- `/` retorna 200.

## Verificação
Definição de pronto (AGENTS.md §7). Extra: `python manage.py check --deploy --settings=config.settings.prod` — registrar avisos esperados no relatório.

## Roteiro de teste manual
1. `docker compose up -d db` → `docker compose ps` mostra `healthy`.
2. `runserver` → abrir `http://127.0.0.1:8000/` e `/saude/`.
3. Criar superusuário por e-mail e entrar em `/admin/`.

## Fora de escopo
Qualquer tela de login própria (fase 02), layout visual (fase 01) e qualquer outro model.

## Ao terminar
Relatório em `docs/relatorios/fase-00.md`, commit final e **parar para revisão**.
