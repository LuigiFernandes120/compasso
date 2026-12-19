# Fase 18 — Perfis públicos

**Branch:** `fase/18-perfis-publicos` · **Depende de:** fase 17 · **Tamanho:** M

## Objetivo
Cada perfil artístico pode ter uma página pública, sem login, com nome artístico, foto, biografia, gêneros, discografia (somente lançamentos publicados) e links das plataformas — com o dono controlando o que aparece e o administrador podendo moderar.

## Leia antes
`docs/decisoes.md` (D-010, D-014), `docs/modelo-de-dados.md` (`ArtistProfile` — flags públicas), `AGENTS.md` §4 (segurança).

## Tarefas

- [ ] **18.1 Modelo**: completar `ArtistProfile` (campos já definidos): `is_public`, `show_bio`, `show_photo`, `show_genres`, `show_discography`, `show_links`, e adicionar `moderated_hidden` (bool) e `moderation_note` (texto). Migration. Padrão: **tudo privado** (`is_public=False`, todos os `show_*=False`).
- [ ] **18.2 Configuração pelo dono** (`/artistas/<id>/publico/`): interruptor “Tornar perfil público”, interruptores por bloco, edição do **slug** (único, regras de caracteres, palavras reservadas, aviso de que o link muda), **pré-visualização** (renderiza a página pública sem publicar), copiar link. Perfil `moderated_hidden` mostra aviso e impede publicar.
- [ ] **18.3 Páginas públicas** (`/a/<slug>/`):
  - Sem autenticação. Retorna **404** se o perfil não existe, está na lixeira, não é público ou está moderado.
  - Mostra apenas os blocos habilitados: foto, nome artístico, biografia (texto escapado, quebras de linha), gêneros, **discografia** (somente `Release.status = released`, ordenada por data decrescente, com capa, tipo, ano, links de plataformas) e links do perfil.
  - **Nada de dados privados**: sem e-mails, membros, métricas, financeiro, direitos, composições não lançadas. Teste automatizado procura esses dados no HTML.
  - Layout `public_base.html` próprio (sem barra lateral), tema claro/escuro, responsivo o bastante para leitura, `<title>` e metadados Open Graph (título, descrição, imagem).
  - Cabeçalhos: `Cache-Control: public, max-age=300`; `X-Content-Type-Options: nosniff`.
- [ ] **18.4 Mídia pública** (rotas dedicadas, sem expor `MEDIA_ROOT`): `/midia/publico/<slug>/foto/` e `/midia/publico/<slug>/capa/<release_id>/` — só servem se o perfil é público, o bloco correspondente está habilitado e (para capa) o lançamento está `released`; caso contrário 404. Caminho real nunca aparece na resposta.
- [ ] **18.5 Links** (`PlatformLink`): validar esquema `http/https`; exibir com `rel="noopener noreferrer nofollow"` e `target="_blank"`; ícone por plataforma.
- [ ] **18.6 Moderação (Django Admin)**: lista de perfis públicos com busca; ação “Ocultar perfis selecionados” (define `moderated_hidden` e `is_public=False`, exigindo nota) e “Reexibir”. Campos de moderação editáveis apenas por superusuário/staff.
- [ ] **18.7 Descoberta mínima**: `/artistas-publicos/` — lista simples com os perfis públicos (foto, nome, gêneros), busca por nome, paginação 24. Link no rodapé da home deslogada.
- [ ] **18.8 Segurança**: `robots` permitidos nas páginas públicas e **bloqueados** (`noindex`) em todo o restante via cabeçalho `X-Robots-Tag` em middleware para rotas fora de `/a/` e `/artistas-publicos/`.

## Critérios de aceite
- Em janela anônima, `/a/<slug>/` só funciona depois de o dono ativar; desativar um bloco o remove na hora; tornar privado devolve 404.
- Lançamento não publicado não aparece, nem a capa dele (404 na URL direta da imagem).
- Admin oculta o perfil → 404 público e aviso ao dono.
- Nenhum dado privado vaza na página pública ou nas mídias.

## Testes obrigatórios
- Matriz de visibilidade: cada flag × presença/ausência no HTML.
- Lançamentos `planned`/`scheduled` ocultos; `released` visíveis na ordem correta.
- 404 para: inexistente, lixeira, privado, moderado.
- Slug: único, reservado, caracteres inválidos, renomear mantém unicidade.
- Mídia pública: perfil privado, bloco desligado, lançamento não publicado → 404; sucesso com cabeçalhos corretos.
- Escape de HTML na biografia e nos links (`javascript:` recusado).
- Varredura de vazamento: o HTML não contém e-mails nem dados financeiros do banco de teste.
- `X-Robots-Tag` nas rotas privadas.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Configurar um perfil, abrir em janela anônima, alternar blocos, marcar um lançamento como lançado e conferir a discografia; moderar pelo Admin.

## Fora de escopo
Domínios próprios, SEO avançado, comentários ou formulário de contato público, player embutido.

## Ao terminar
Relatório `docs/relatorios/fase-18.md`, commit e **parar para revisão**.
