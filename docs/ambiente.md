# Ambiente de desenvolvimento

Registro do ambiente real detectado na tarefa 00.1 (fase 00), em 19/12/2026.

| Item | Comando | Resultado |
|---|---|---|
| Sistema operacional | `cat /etc/os-release`, `uname -srm` | Ubuntu 24.04.5 LTS (Noble Numbat), kernel Linux 7.0.0-44-generic x86_64 |
| Python | `python --version` | Python 3.12.3 (`/usr/bin/python3.12`) |
| Git | `git --version` | git version 2.43.0 |
| Docker | `docker --version` | **não instalado** (`docker: comando não encontrado`) |
| Docker Compose | `docker compose version` | **não instalado** |
| uv | `uv --version` | uv 0.5.20 |
| PostgreSQL nativo | `psql --version`, `pg_lsclusters` | PostgreSQL **16.16** (cluster `16/main`, porta 5432, online). Pacote `postgresql-17` não disponível nos repositórios apt configurados |

## Decisão sobre o banco (DA-001)

- Docker ausente e PostgreSQL 17 não instalado. A pessoa escolheu **PostgreSQL 17 nativo**
  (repositório oficial PGDG), cluster `17/main` na porta **5433**, usuário e banco `compasso`.
- A porta 5432 continua com o PostgreSQL 16 do sistema, que o projeto não usa.
- Instalação (feita pela pessoa, porque exige `sudo`):

```bash
sudo apt install -y postgresql-common
sudo /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh
sudo apt install -y postgresql-17
sudo -u postgres psql -p 5433 -c "CREATE ROLE compasso LOGIN CREATEDB PASSWORD 'compasso';"
sudo -u postgres createdb -p 5433 -O compasso compasso
```

## Pacotes Python instalados (uv.lock)

| Pacote | Versão |
|---|---|
| Django | 5.2.20 |
| psycopg / psycopg-binary | 3.3.10 |
| django-environ | 0.14.0 |
| django-htmx | 1.29.0 |
| django-crispy-forms | 2.7 |
| crispy-bootstrap5 | 2026.9 |
| Pillow | 13.0.0 |
| openpyxl | 3.1.5 |
| pytest / pytest-django / pytest-cov | 9.2.0 / 4.14.0 / 7.1.0 |
| factory-boy | 3.3.3 |
| time-machine | 3.6.0 |
| ruff | 0.17.8 |
| pre-commit | 4.7.0 |

## Bibliotecas de front-end (static/vendor/)

A preencher nas fases que as adicionarem.
