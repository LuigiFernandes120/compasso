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

## Situação

- Python 3.12+ atendido; `uv` disponível (será usado para dependências).
- Docker ausente: a stack (AGENTS.md §2, D-073) prevê PostgreSQL 17 via Docker Compose.
  A alternativa da fase é PostgreSQL 17 nativo, que também não está instalado (só existe o 16).
  Aguardando decisão da pessoa responsável antes de seguir (ver relatório da fase 00).

## Bibliotecas de front-end (static/vendor/)

A preencher nas fases que as adicionarem.
