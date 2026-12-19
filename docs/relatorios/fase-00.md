# Relatório da fase 00 — Ambiente e esqueleto do projeto

- **Data:** 19/12/2026
- **Branch:** `fase/00-ambiente-esqueleto`
- **Último commit:** ver `git log -1` (commit final da fase: `docs: add phase 00 report`)

## O que foi entregue

- Ambiente detectado e registrado em `docs/ambiente.md`: Ubuntu 24.04.5, Python 3.12.3, uv 0.5.20. Docker ausente → PostgreSQL 17 nativo na porta 5433 (DA-001).
- Repositório Git com commit inicial dos documentos na `main`; todo o resto na branch da fase.
- `pyproject.toml` + `uv.lock` (Django 5.2.20 e demais dependências listadas), `docker-compose.yml` (`postgres:17`, healthcheck), `.env.example` e `.env` local com `SECRET_KEY` gerada.
- Projeto Django com settings `base/dev/prod/test`, os 11 apps em `apps/` (sem models além do `User`).
- `accounts.User` com login por e-mail, unicidade sem diferenciar maiúsculas (no manager e no banco), `UserManager` e Admin adaptado. Migration `0001_initial`.
- `GET /` (página mínima) e `GET /saude/` (JSON; 503 se o banco falhar), sem autenticação.
- pytest com fixtures (`user`, `other_user`, `auth_client`) e `UserFactory`; ruff; pre-commit instalado; CI em `.github/workflows/ci.yml` (só verifica, não publica); README.

## Decisões do agente

- **DA-001:** PostgreSQL 17 nativo (PGDG), porta 5433; o `docker-compose.yml` continua no repositório.
- **DA-002:** e-mail gravado inteiro em minúsculas, `UniqueConstraint(Lower("email"))`, login que não diferencia maiúsculas.
- **DA-003:** usuário sem senha → senha inutilizável; superusuário exige senha; `create_user` valida com `full_clean`.
- **DA-004:** `LOGIN_URL = "admin:login"` até a fase 02.
- **DA-005:** dependências de desenvolvimento em `[dependency-groups]` do uv, sem `requirements/*.txt`.
- **DA-006:** a cobertura ignora migrations e testes.

## Resultado da Definição de pronto

Executada contra um cluster PostgreSQL **temporário** (versão 16, porta 5499, criado só para verificação), porque o PostgreSQL 17 ainda não estava instalado (ver Pendências).

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 125 files already formatted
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
| 1. `docker compose up -d db` → `healthy` | **não executado**: Docker não está instalado (DA-001). Equivalente nativo: pendente da instalação do PostgreSQL 17 |
| 2. `runserver` → `/` e `/saude/` | ok (banco temporário): `/` → 200 com “Compasso”; `/saude/` → 200 `{"status": "ok", "database": "ok"}`; com o banco parado → 503 `{"status": "error", "database": "error"}` e erro registrado no log |
| 3. `createsuperuser` por e-mail e login em `/admin/` | ok (banco temporário): o comando pede `E-mail:` (sem username); `Admin@Exemplo.com` salvo como `admin@exemplo.com`; login no Admin → 302 para `/admin/`, lista “Usuários” visível |

## Pendências, riscos e backlog

- **Pendente (depende da pessoa):** instalar o PostgreSQL 17 e criar o usuário e o banco `compasso` (comandos em `docs/ambiente.md`). Depois, rodar `migrate`, a Definição de pronto e os passos 2–3 do roteiro no banco real.
- O `docker-compose.yml` e o CI (`.github/workflows/ci.yml`) foram escritos mas não executados (sem Docker local, e sem push por regra).
- O git deste repositório tem `user.name`/`user.email` configurados só localmente (`git config` sem `--global`), porque a configuração global não tinha esses dados.
- Backlog: nada novo nesta fase.
