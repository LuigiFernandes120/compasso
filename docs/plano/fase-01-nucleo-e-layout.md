# Fase 01 — Núcleo (`core`) e layout base

**Branch:** `fase/01-nucleo-layout` · **Depende de:** fase 00 · **Tamanho:** M

## Objetivo
Entregar a base reutilizável por todas as fases: modelos abstratos, exclusão lógica, busca insensível a acentos, arquivos estáticos de terceiros, layout com barra lateral, tema claro/escuro, páginas de erro e componentes de interface.

## Leia antes
`AGENTS.md` §3 e §4, `docs/decisoes.md` (D-027, D-035, D-036, D-060, D-061).

## Tarefas

- [ ] **01.1 Modelos abstratos** em `apps/core/models.py`:
  - `TimeStampedModel` (`created_at` auto_now_add, `updated_at` auto_now).
  - `SoftDeleteModel` com `deleted_at`; `SoftDeleteQuerySet` (`.alive()`, `.deleted()`, `.delete()` marca em lote, `.restore()`, `.older_than(days)`); manager padrão = só vivos; `all_objects` = todos; métodos `soft_delete()`, `restore()`, `hard_delete()`.
  - Registro `core.trash.registry` onde cada app registrará seus modelos 🗑 (label, queryset de lixeira, função de permissão) — usado pela lixeira (fase 04) e pelo `purge_trash`.
- [ ] **01.2 Comando `purge_trash`**: remove definitivamente itens registrados com `deleted_at` anterior a 30 dias (`--days`, `--dry-run`). Imprime contagem por modelo.
- [ ] **01.3 Extensão `unaccent`.** Migration em `apps/core/migrations/` usando `UnaccentExtension()`. Helper `core.search.icontains_unaccent(qs, field, term)` (usa `__unaccent__icontains`) e teste com “Coração” × “coracao”.
- [ ] **01.4 Estáticos de terceiros** em `static/vendor/`: baixar versões **fixas** de Bootstrap 5.3 (CSS+JS bundle), Bootstrap Icons (CSS + fontes), HTMX 2.x, Chart.js 4.x e SortableJS. Criar `static/vendor/VERSIONS.md` com nome, versão, URL de origem e SHA-256 de cada arquivo. Sem CDN.
- [ ] **01.5 CSS da identidade** em `static/css/app.css`: variáveis `--cp-primary: #7C5CFF`, `--cp-navy: #0F1226`, `--cp-accent: #2DD4BF`; sobrescrever `--bs-primary` e afins; versões para `[data-bs-theme="dark"]` (fundo marinho) e claro; estilos da barra lateral, cartões, badges de status/etapa, estado vazio, Kanban (apenas classes base), tabela compacta.
- [ ] **01.6 Tema claro/escuro.** `static/js/theme.js`: script **inline no `<head>`** que aplica `data-bs-theme` antes de renderizar (evita “flash”); botão de alternância no topo (ícone sol/lua); preferência em `localStorage` (`compasso-theme`: `light|dark|auto`), padrão `auto` = `prefers-color-scheme`. Dispara evento `themechange` (usado pelos gráficos na fase 13).
- [ ] **01.7 Templates base.**
  - `templates/base.html`: `<html lang="pt-br">`, barra lateral fixa (logo, itens de navegação), topo (campo de busca — ação definida na fase 04, sino de notificações — placeholder até a fase 17, alternador de tema, menu do usuário), área de mensagens (`django.contrib.messages` → alertas Bootstrap dispensáveis), `{% block content %}`, rodapé discreto com links de termos/privacidade (placeholders até a fase 19).
  - `<body hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'>` para HTMX; indicador de carregamento global (`htmx-indicator`).
  - `templates/auth_base.html` (cartão centralizado) para telas sem barra lateral.
  - `templates/public_base.html` (placeholder simples; completado na fase 18).
- [ ] **01.8 Navegação configurável** em `apps/core/navigation.py`: lista de itens (`label`, `icon`, `url_name`, `section`). Um context processor monta o menu e **omite itens cujo `url_name` ainda não existe** (via `reverse` em `try/except NoReverseMatch`) e marca o item ativo. Itens previstos: Início, Composições, Projetos, Tarefas, Lançamentos, Painel, Direitos, Financeiro, Calendário, Lixeira.
- [ ] **01.9 Componentes** (`templates/components/`): `pagination.html` (a partir de `page_obj`, preserva querystring), `empty_state.html`, `confirm_modal.html` (Bootstrap modal reutilizável para ações destrutivas, com formulário POST), `form_field.html`, `badge_status.html`. Templatetags em `apps/core/templatetags/core_tags.py`: `money` (R$ 1.234,56 / US$), `percent`, `date_br`, `query_string`.
- [ ] **01.10 Páginas de erro** `403.html`, `404.html`, `500.html` em pt-BR dentro do layout (500 sem dependências de contexto). Handlers configurados.
- [ ] **01.11 Home.** `GET /`: visitante vê uma página de apresentação com botões “Entrar” e “Criar conta” (links reais na fase 02); usuário logado vê o painel inicial **vazio** com os cartões de widgets como placeholders (preenchidos nas fases seguintes). Substitui a home da fase 00.
- [ ] **01.12 Utilitários**: `core.pagination.paginate(request, qs, per_page=20)`; `core.http.htmx_redirect`; `core.forms.BootstrapFormMixin` (adiciona classes aos widgets quando não usar crispy).

## Critérios de aceite
- Layout idêntico e legível nos dois temas; alternar o tema persiste após recarregar e **não há “flash”**.
- Sem nenhuma requisição a hosts externos (conferir aba Network).
- `purge_trash --dry-run` funciona com um modelo de teste registrado.
- Páginas 403/404/500 renderizam em pt-BR com o layout.
- Itens de menu ainda inexistentes não aparecem.

## Testes obrigatórios
- `SoftDeleteModel` com modelo de teste (app de testes dentro de `apps/core/tests/`): `delete()` marca; manager oculta; `all_objects` mostra; `restore()`; `older_than`; queryset em lote.
- `purge_trash`: remove só os com mais de 30 dias; `--dry-run` não remove.
- `icontains_unaccent` com acentos e caixa.
- Templatetag `money` (BRL/USD, milhar, negativo, zero, `Decimal`).
- Context processor do menu: omite `url_name` inexistente; marca ativo.
- Render de 404/403 com status correto.

## Verificação
Definição de pronto + conferir `static/vendor/VERSIONS.md` completo.

## Roteiro de teste manual
Abrir `/` deslogado e logado (criar usuário pelo Admin se necessário), alternar tema, recarregar, redimensionar a janela (barra lateral), abrir uma URL inexistente.

## Fora de escopo
Login/cadastro (fase 02), busca global funcional (fase 04), notificações reais (fase 17).

## Ao terminar
Relatório `docs/relatorios/fase-01.md`, commit e **parar para revisão**.
