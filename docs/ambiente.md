# Ambiente de desenvolvimento

Registro do ambiente real detectado na tarefa 00.1 (fase 00), em 19/12/2026.

| Item | Comando | Resultado |
|---|---|---|
| Sistema operacional | `cat /etc/os-release`, `uname -srm` | Ubuntu 24.04.5 LTS (Noble Numbat), kernel Linux 7.0.0-44-generic x86_64 |
| Python | `python --version` | Python 3.12.3 (`/usr/bin/python3.12`) |
| Git | `git --version` | git version 2.43.0 |
| Docker | `docker --version` | não instalado na detecção inicial; depois instalado pela pessoa: **Docker version 29.1.3** (pacote `docker.io` do Ubuntu) |
| Docker Compose | `docker compose version` | depois instalado: **Docker Compose version 2.40.3** (`docker-compose-v2`) |
| uv | `uv --version` | uv 0.5.20 |
| PostgreSQL nativo | `psql --version`, `pg_lsclusters` | PostgreSQL **16.16** (cluster `16/main`, porta 5432, online). Pacote `postgresql-17` não disponível nos repositórios apt configurados |

## Banco de dados (DA-001 → DA-007)

- Na detecção inicial não havia Docker nem PostgreSQL 17. A primeira escolha foi PostgreSQL 17
  nativo (DA-001), mas a pessoa preferiu instalar o Docker:

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2
sudo usermod -aG docker $USER
```

- Banco em uso: contêiner `postgres:17` (**PostgreSQL 17.12**), volume `compasso_pgdata`,
  porta `127.0.0.1:5433` (DA-007). A porta 5432 continua com o PostgreSQL 16 do sistema, que o
  projeto não usa.
- Enquanto a sessão não for reaberta, o grupo `docker` pode não valer no terminal atual: use
  `newgrp docker` ou `sg docker -c "docker compose up -d db"`.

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

Adicionadas na fase 01, a partir dos tarballs oficiais do registro npm (DA-011). Hashes
SHA-256 de cada arquivo em `static/vendor/VERSIONS.md`.

| Biblioteca | Versão | Arquivos |
|---|---|---|
| Bootstrap | 5.3.9 | `bootstrap.min.css`, `bootstrap.bundle.min.js` (+ `.map`) |
| Bootstrap Icons | 1.13.2 | `bootstrap-icons.min.css`, `fonts/bootstrap-icons.woff2`, `.woff` |
| HTMX | 2.0.11 | `htmx.min.js` |
| Chart.js | 4.6.3 | `chart.umd.min.js` (+ `.map`) |
| SortableJS | 1.15.7 | `Sortable.min.js` |

## Segunda máquina (Windows, fase 04)

| Item | Resultado |
|---|---|
| Sistema operacional | Windows 11 Pro (10.0.26300) |
| Python | 3.15.3, com os pacotes nas versões do `uv.lock` no `.venv` (o CI continua no 3.12) |
| uv | 0.14.0, instalado dentro do `.venv` |
| Docker | não instalado |
| Banco | PostgreSQL 17.12 portátil (binários oficiais da EDB), porta `127.0.0.1:5433`, em pasta **temporária**: serve só para os testes do agente. Para uso contínuo, instalar o Docker ou o PostgreSQL 17 (ver README) |
