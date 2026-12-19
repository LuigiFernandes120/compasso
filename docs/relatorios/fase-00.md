# Relatório da fase 00 — Ambiente e esqueleto do projeto

- **Data:** 19/12/2026
- **Branch:** `fase/00-ambiente-esqueleto`
- **Último commit:** o commit final da fase (`docs: finalize phase 00 with docker database`); ver `git log -1`

## O que foi entregue

- Ambiente detectado e registrado em `docs/ambiente.md`: Ubuntu 24.04.5, Python 3.12.3, uv 0.5.20. Docker ausente na detecção inicial; a pessoa o instalou e o banco roda em Docker (PostgreSQL 17.12, porta 5433, DA-007).
- Repositório Git com commit inicial dos documentos na `main`; todo o resto na branch da fase.
- `pyproject.toml` + `uv.lock` (Django 5.2.20 e demais dependências listadas), `docker-compose.yml` (`postgres:17`, healthcheck), `.env.example` e `.env` local com `SECRET_KEY` gerada.
- Projeto Django com settings `base/dev/prod/test`, os 11 apps em `apps/` (sem models além do `User`).
- `accounts.User` com login por e-mail, unicidade sem diferenciar maiúsculas (no manager e no banco), `UserManager` e Admin adaptado. Migration `0001_initial`.
- `GET /` (página mínima) e `GET /saude/` (JSON; 503 se o banco falhar), sem autenticação.
- pytest com fixtures (`user`, `other_user`, `auth_client`) e `UserFactory`; ruff; pre-commit instalado; CI em `.github/workflows/ci.yml` (só verifica, não publica); README.

## Decisões do agente

- **DA-001:** PostgreSQL 17 nativo, porta 5433 (substituída pela DA-007).
- **DA-007:** PostgreSQL 17 via Docker Compose, porta 5433 do host, ligada só a `127.0.0.1`.
- **DA-002:** e-mail gravado inteiro em minúsculas, `UniqueConstraint(Lower("email"))`, login que não diferencia maiúsculas.
- **DA-003:** usuário sem senha → senha inutilizável; superusuário exige senha; `create_user` valida com `full_clean`.
- **DA-004:** `LOGIN_URL = "admin:login"` até a fase 02.
- **DA-005:** dependências de desenvolvimento em `[dependency-groups]` do uv, sem `requirements/*.txt`.
- **DA-006:** a cobertura ignora migrations e testes.

## Resultado da Definição de pronto

Executada contra o banco real (contêiner `postgres:17`, PostgreSQL 17.12, `127.0.0.1:5433`), depois de `migrate`.
Uma primeira rodada, antes da instalação do Docker, num PostgreSQL 16 temporário, também tinha passado.

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 126 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 24 passed; Total coverage: 100.00%
$ pre-commit run --all-files                        → todos os hooks Passed
$ python manage.py check --deploy --settings=config.settings.prod
  → 1 aviso esperado: security.W021 (SECURE_HSTS_PRELOAD=False, de propósito: o projeto não tem
    domínio público e o preload é difícil de reverter)
```

## Resultado do roteiro manual

| Passo | Resultado |
|---|---|
| 1. `docker compose up -d db` → `docker compose ps` mostra `healthy` | ok: `compasso-db-1  postgres:17  Up (healthy)  127.0.0.1:5433->5432/tcp` |
| 2. `runserver` → `/` e `/saude/` | ok: `/` → 200 com “Compasso”; `/saude/` → 200 `{"status": "ok", "database": "ok"}`. Extra: com `docker compose stop db` → 503 `{"status": "error", "database": "error"}` e erro no log |
| 3. Superusuário por e-mail e login em `/admin/` | ok: o comando pede `E-mail:` (sem username); `Teste.Admin@Exemplo.com` salvo como `teste.admin@exemplo.com`; login → 302 para `/admin/` e o usuário aparece na lista. O superusuário de teste foi apagado depois; o banco ficou sem usuários |

Os passos foram executados pelo agente via terminal (`curl`), não num navegador; a pessoa confirma na revisão.

## Pendências, riscos e backlog

- Para começar a usar: `uv run python manage.py createsuperuser` (o banco está migrado e vazio).
- O CI (`.github/workflows/ci.yml`) foi escrito mas não executado (sem push, por regra).
- O git deste repositório tem `user.name`/`user.email` configurados só localmente (`git config` sem `--global`), porque a configuração global não tinha esses dados.
- Backlog: nada novo nesta fase.
