# Relatório da fase 01 — Núcleo (`core`) e layout base

- **Data:** 19/12/2026
- **Branch:** `fase/01-nucleo-layout` (a partir da `main` em `55c5ba6`, com a fase 00)
- **Último commit:** o commit final da fase (`docs: add phase 01 report, agent decisions and environment`); ver `git log -1`

## O que foi entregue

- **Modelos abstratos** em `apps/core/models.py`: `TimeStampedModel` e `SoftDeleteModel`. O manager padrão esconde a lixeira e o `all_objects` mostra tudo; o QuerySet tem `alive`, `deleted`, `delete` (em lote, lógico), `restore`, `hard_delete` e `older_than`. Registro da lixeira em `apps/core/trash.py`.
- **`purge_trash`** com `--days` (padrão 30) e `--dry-run`, mostrando a contagem por modelo.
- **Extensão `unaccent`** (migration `core.0001`) e `core.search.icontains_unaccent`: "coracao" encontra "Coração".
- **Bibliotecas em `static/vendor/`**, com versões fixas e SHA-256 em `VERSIONS.md`: Bootstrap 5.3.9, Bootstrap Icons 1.13.2, HTMX 2.0.11, Chart.js 4.6.3 e SortableJS 1.15.7. Nenhuma CDN.
- **Identidade visual** em `static/css/app.css`: violeta, marinho e menta, temas claro e escuro, barra lateral, cartões, badges, estado vazio, base do Kanban e tabela compacta. O tema claro/escuro/automático não pisca na troca, fica salvo no `localStorage` e dispara o evento `themechange`.
- **Layout**: `base.html` (barra lateral fixa, topo com busca, sino, tema e menu do usuário, mensagens, rodapé, CSRF do HTMX e indicador de carregamento), além de `auth_base.html` e `public_base.html`. O menu vem de `navigation.py` e omite as rotas que ainda não existem.
- **Componentes**: paginação, estado vazio, modal de confirmação (POST), campo de formulário e badge. Templatetags `money`, `percent`, `date_br`, `query_string` e `url_if_exists`. Utilitários `paginate`, `htmx_redirect` e `BootstrapFormMixin`.
- **Páginas 403/404/500** em pt-BR, com handlers próprios (a 500 não depende de contexto). A home de `/` mostra a apresentação ao visitante e o painel com 6 cartões vazios a quem está logado.

## Decisões do agente

- **DA-008:** as bases abstratas são independentes; `delete()` é sempre lógico e `hard_delete()` é explícito; a lixeira nega tudo por padrão.
- **DA-009:** script inline no `<head>` mais `theme.js` com `defer`; seletor com três opções.
- **DA-010:** nomes de rota previstos para os itens do menu (ajustáveis em `navigation.py`).
- **DA-011:** bibliotecas vindas dos tarballs oficiais do npm, com os `.map`; `vendor/` fica fora dos hooks; um teste confere os hashes.
- **DA-012:** formato de `money`, `percent` e `date_br`; `query_string` próprio mantido.
- **DA-013:** busca, sino, termos, privacidade e cadastro ficam visíveis mas inativos até as fases deles; entrar e sair continuam pelo Admin.
- **DA-014:** `/` com dois templates; menu oculto para visitantes; `offcanvas-lg` abaixo de 992 px.
- **DA-015:** `purge_trash` com uma transação por modelo; busca vazia não filtra.

## Resultado da Definição de pronto

Executada contra o banco real (contêiner `postgres:17`, `127.0.0.1:5433`), depois de `migrate` (aplicou `core.0001_unaccent_extension`).

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 154 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected (também com config.settings.test)
$ pytest --cov=apps --cov-fail-under=70             → 116 passed; Total coverage: 99.63%
$ pre-commit run --all-files                        → todos os hooks Passed
$ python manage.py check --deploy --settings=config.settings.prod
  → 1 aviso esperado: security.W021 (SECURE_HSTS_PRELOAD=False, de propósito; ver fase 00)
```

Verificação extra: `static/vendor/VERSIONS.md` está completo. O teste `test_vendor.py` confere que todo arquivo listado tem o hash registrado e que nenhum arquivo ficou fora da lista.

## Resultado do roteiro manual

Executado pelo agente via terminal (`runserver` + `curl`), não num navegador. Os itens visuais ficam para a pessoa confirmar.

| Passo | Resultado |
|---|---|
| Abrir `/` deslogado | ok: 200, página de apresentação com "Entrar" (leva a `/admin/login/`) e "Criar conta" (desativado até a fase 02) |
| Criar usuário e abrir `/` logado | ok: superusuário temporário `roteiro.fase01@exemplo.com`, login pelo Admin → 302 para `/` → 200 com o painel (6 cartões), a barra lateral só com "Início" marcado como ativo, o seletor de tema com as três opções e o menu do usuário (Administração, Sair). Usuário apagado no fim |
| Sem requisições externas | ok (no HTML): todos os `src`/`href` da página são locais (`/static/...`); arquivos do vendor, `app.css` e `theme.js` respondem 200. **A pessoa confere a aba Network no navegador** |
| Alternar o tema e recarregar (sem "flash") | não verificável por terminal: o script que aplica o tema está no `<head>`, antes do CSS (há teste para isso). **A pessoa confirma no navegador** |
| Redimensionar a janela (barra lateral) | não verificável por terminal: abaixo de 992 px a barra vira painel deslizante, aberto pelo botão ☰ do topo. **A pessoa confirma** |
| Abrir uma URL inexistente | ok: com `DEBUG=True` (settings `dev`) aparece a página técnica do Django, como esperado; com `DEBUG=False` (`--settings=config.settings.prod --insecure`, sem redirecionamento HTTPS) responde 404 com "Página não encontrada" em pt-BR, dentro do layout. A 403 e a 500 estão cobertas por testes |

Para ver as páginas de erro personalizadas localmente:

```bash
SECURE_SSL_REDIRECT=False SECURE_HSTS_SECONDS=0 ALLOWED_HOSTS=127.0.0.1 \
  uv run python manage.py runserver --insecure --settings=config.settings.prod
```

## Pendências, riscos e backlog

- **Atenção (segurança):** há dois arquivos não versionados na raiz do repositório, `ssh -T ggit@github.com` e `ssh -T ggit@github.com.pub`. É uma chave SSH (privada e pública) que o `ssh-keygen` salvou com esse nome. Para garantir que nunca entre num commit, o agente a adicionou a `.git/info/exclude` (arquivo local, não versionado). Recomenda-se mover os dois arquivos para `~/.ssh/` (ex.: `id_ed25519` e `id_ed25519.pub`) e cadastrar a chave pública no GitHub.
- Os nomes de rota do menu (DA-010) são uma previsão; as fases seguintes devem usá-los ou ajustar `navigation.py`.
- A barra lateral só tem "Início" por enquanto, porque as demais telas ainda não existem.
- Enviados ao backlog (`docs/backlog.md`): trocar `query_string` pelo `{% querystring %}` nativo; CSP estrita (só se houver deploy).
