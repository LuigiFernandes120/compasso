# Compasso

Aplicação web em Django para gerenciar produções musicais: da composição ao desempenho em
plataformas de streaming, passando por colaboração, fluxo de produção, lançamentos, direitos
autorais, royalties e finanças. Projeto acadêmico/portfólio, executado **somente localmente**.

> Regras do projeto: [`AGENTS.md`](AGENTS.md) · Decisões: [`docs/decisoes.md`](docs/decisoes.md) ·
> Ambiente usado no desenvolvimento: [`docs/ambiente.md`](docs/ambiente.md)

## Pré-requisitos

- Python **3.12+**
- [uv](https://docs.astral.sh/uv/) (gerenciador de dependências)
- PostgreSQL **17**, de uma destas formas:
  - **Docker** + Docker Compose (o `docker-compose.yml` sobe só o banco); ou
  - PostgreSQL 17 **nativo** (alternativa sem Docker; a máquina de desenvolvimento usa Docker, DA-007)
- Git

O banco usa a porta **5433** por padrão, para não conflitar com um PostgreSQL já instalado
na 5432. Ajuste `POSTGRES_PORT` e `DATABASE_URL` no `.env` se precisar.

## Primeiros passos

### 1. Configuração

```bash
cp .env.example .env
```

PowerShell:

```powershell
Copy-Item .env.example .env
```

Edite o `.env` e troque `SECRET_KEY` por uma chave nova. Para gerar uma, depois de instalar as
dependências (passo 3):

```bash
uv run python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

### 2. Banco de dados

**Com Docker:**

```bash
docker compose up -d db
docker compose ps        # o serviço db deve aparecer como "healthy"
```

**Com PostgreSQL 17 nativo (Ubuntu):** crie o usuário e o banco com as credenciais do `.env`.
`CREATEDB` é necessário porque os testes criam um banco temporário.

```bash
sudo -u postgres psql -p 5433 -c "CREATE ROLE compasso LOGIN CREATEDB PASSWORD 'compasso';"
sudo -u postgres createdb -p 5433 -O compasso compasso
```

### 3. Dependências, migrations e superusuário

```bash
uv sync                               # cria .venv e instala tudo (inclusive dev)
uv run python manage.py migrate
uv run python manage.py createsuperuser   # pede e-mail e senha (não há username)
uv run python manage.py runserver
```

Abra:

- <http://127.0.0.1:8000/>: página inicial
- <http://127.0.0.1:8000/saude/>: verificação de saúde (`{"status": "ok", "database": "ok"}`,
  ou HTTP 503 se o banco estiver fora)
- <http://127.0.0.1:8000/admin/>: Admin (entre com o e-mail do superusuário)

Os arquivos enviados ficam fora do repositório, por padrão em `../compasso_media`
(variável `MEDIA_ROOT`).

## Qualidade e testes

Os comandos são iguais em bash e PowerShell:

```bash
uv run ruff check .                                   # lint
uv run ruff format --check .                          # formatação (sem --check para corrigir)
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run pytest --cov=apps --cov-fail-under=70          # testes com cobertura mínima de 70%
```

Os testes usam `config.settings.test` (definido no `pyproject.toml`) e precisam do banco no ar.

### Pre-commit

```bash
uv run pre-commit install          # uma vez por clone
uv run pre-commit run --all-files  # rodar manualmente
```

Com o venv ativado (`source .venv/bin/activate` no bash, `.venv\Scripts\Activate.ps1` no
PowerShell), dá para omitir o `uv run`.

## Contas

- Cadastro em `/conta/cadastro/` e login em `/conta/entrar/` (por e-mail).
- Em desenvolvimento, os e-mails ("esqueci a senha", confirmação de troca de e-mail)
  aparecem no terminal do `runserver`.
- Após 5 senhas erradas em 15 minutos para o mesmo e-mail e IP, o login fica bloqueado
  por 15 minutos; "esqueci a senha" aceita 5 pedidos por hora por IP. Para liberar
  antes, reinicie o `runserver` (os contadores ficam na memória).
- No primeiro acesso, a pessoa passa pelo assistente em `/bem-vindo/` (funções, perfil
  artístico opcional e primeiros passos). Contas criadas com `createsuperuser` também
  passam por ele; o Admin continua liberado.
- `/conta/exportar/` baixa um ZIP com os dados da pessoa, e `/conta/excluir/` encerra a conta.
  O que entra, o que some e o que fica está em `docs/lgpd.md`. Os textos de `/termos/` e
  `/privacidade/` são um modelo: ao mudá-los, aumente `TERMS_VERSION` em `config/settings/base.py`.
- `/admin/`: painel de métricas, usuários e moderação. Crie o acesso com
  `python manage.py createsuperuser`.

## Colaboração

- `/projetos/`: coleções de composições. Quem é membro do projeto tem o mesmo papel em todas
  as composições dele.
- Aba Compartilhamento (e tela do projeto): membros, papéis, convites e transferência. As
  regras estão em `docs/permissoes.md`.
- Os convites saem por e-mail (no terminal do `runserver`, em desenvolvimento) e valem 7 dias.
  O prazo é conferido no uso; para atualizar também os que ninguém abriu, agende
  `uv run python manage.py expire_invitations`.
- Abas Comentários (também em cada arquivo) e Atividade; `/projetos/<id>/atividade/` reúne o que
  aconteceu no projeto e nas composições dele. Só `log_activity` grava eventos.
- `/gerenciados/`: composições liberadas ao empresário, somente para leitura.

## Perfis

- `/perfil/`: nome de exibição, bio, funções e foto. `/artistas/`: perfis artísticos,
  membros e transferência de propriedade. `/artistas/<id>/vinculos/` e `/vinculos/`:
  convites de empresário. `/participantes/`: pessoas citadas nos créditos.
- Fotos (JPG, PNG ou WebP, até 2 MB) são reduzidas para 512 px, perdem os metadados e
  ficam em `media/profiles/`, servidas só a quem está logado.
- `/artistas/<id>/publico/`: página pública do artista, privada por padrão. O responsável
  escolhe os blocos e o endereço, vê uma prévia e publica em `/a/<slug>/`, que também entra em
  `/artistas-publicos/`. Só essas páginas e suas imagens (`/midia/publico/`) abrem sem login; o
  resto vai com `X-Robots-Tag: noindex`. A moderação fica no Admin, em "Perfis artísticos".

## Composições, busca e lixeira

- `/composicoes/`: lista com filtros, ordenação e paginação; o detalhe tem as abas Resumo
  (dados e créditos) e Letra (seções editadas uma a uma e reordenadas por arrastar).
- Aba Arquivos: áudio (MP3, WAV), imagens, PDF e ZIP de até 100 MB, com versões e player.
  Os arquivos ficam em `MEDIA_ROOT` e só saem por `/midia/arquivo/<id>/`, com login e permissão.
- Aba Versões: salvar um retrato da música com uma nota, comparar duas versões e restaurar uma antiga
  sem perder o estado atual.
- Etapas: a barra no topo da composição muda a etapa (editor ou acima); a aba Fluxo mostra o histórico e
  o tempo em cada uma.
- Aba Tarefas e `/tarefas/` ("Minhas tarefas"): lista ou Kanban, com filtros. O comentarista muda só o
  status das próprias tarefas.
- `/busca/?q=`: composições (título, tags e letra), perfis artísticos e participantes, sem
  diferenciar acentos. Mínimo de 2 caracteres.
- `/lixeira/`: restaura ou apaga de vez o que você excluiu nos últimos 30 dias.

## Lançamentos

- `/lancamentos/`: singles, EPs e álbuns de um perfil artístico, com tracklist, capa, UPC, participantes e
  links por plataforma. É preciso ter um perfil artístico.
- O status vai de planejado a agendado (exige data e uma faixa) e a lançado (exige que a data tenha
  chegado). Marcar como lançado leva as músicas à etapa "Lançada".
- O acesso vem do perfil artístico: membros editam; só o responsável exclui ou desfaz um lançamento.

## Métricas de streaming

- Aba Métricas da composição (streams, visualizações, curtidas, salvamentos, compartilhamentos) e do perfil
  artístico (ouvintes mensais, seguidores): escolha plataforma e mês e preencha a grade. O valor é o do
  período, não o acumulado; dia e semana ficam em "Opções avançadas".
- Grava quem edita a composição ou o responsável pelo perfil artístico; leitores e membros só veem.
- O detalhe do lançamento soma os streams das faixas no último mês registrado.
- `/metricas/importacoes/`: importa CSV ou XLSX (até 5 MB e 20.000 linhas). Baixe o modelo ou envie outra
  planilha e indique as colunas; confira novas, substituídas e erros; confirme. Dá para desfazer cada
  importação enquanto os registros dela não mudarem.
- `/painel/`: gráficos de evolução, plataformas, lançamentos, músicas e artista, com filtros que ficam na URL,
  tabela alternativa em cada gráfico e exportação em CSV. Meses sem registro aparecem como falhas na linha.
- `uv run python manage.py sync_metrics` lista os provedores de integração; nenhum está implementado
  (`docs/integracoes.md`).

## Tarefas de manutenção

```bash
uv run python manage.py purge_trash --dry-run   # mostra o que está na lixeira há mais de 30 dias
uv run python manage.py purge_trash             # apaga esses itens definitivamente (--days N muda o prazo)
```

```bash
uv run python manage.py check_media_orphans     # lista arquivos de mídia sem registro (não apaga nada)
```

```bash
uv run python manage.py check_deadlines         # avisa sobre tarefas a vencer em 2 dias ou vencidas
uv run python manage.py purge_notifications     # apaga notificações lidas há mais de 90 dias
```

Os avisos de prazo só existem se o `check_deadlines` rodar todo dia: veja como agendar estes comandos em
`docs/agendamento.md` (cron no Linux/macOS, Agendador de Tarefas no Windows).

## Estrutura

```
config/            projeto Django (settings em base/dev/prod/test)
apps/              os 11 apps do domínio (core, accounts, profiles, projects, ...)
templates/         base.html, auth_base.html, public_base.html, páginas de erro e components/
static/            css/app.css (identidade visual), js/theme.js, vendor/ (bibliotecas fixas, sem CDN)
docs/              plano por fase, decisões, modelo de dados, permissões, relatórios
```
