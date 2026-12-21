# Fase 07 — Revisão de permissões por rota

As views das fases 04 a 06 já chamavam `require(...)` com a ação definitiva. Por isso a maior parte
mudou de comportamento só porque `effective_role` passou a ler memberships, projetos e vínculos
de empresário. As diferenças de código estão marcadas com **mudou**.

Em todas: sem acesso → 404; vê mas não pode → 403; visitante → login. A conferência automática está em
`tests/test_idor_sweep.py`, que falha se uma rota nova desses apps ficar fora da tabela.

## Rotas das fases 03 a 06

| Área | Rota | Ação ou regra | Observação |
|---|---|---|---|
| composições | `composicoes/` | visible_to | lista; ganhou o filtro `shared` |
| composições | `composicoes/nova/` | login | cria o `Membership` de `owner` |
| composições | `composicoes/<id>/ e /aba/<aba>/` | VIEW | cada aba declara a própria ação |
| composições | `composicoes/<id>/editar/` | EDIT |  |
| composições | `composicoes/<id>/excluir/` | TRASH |  |
| composições | `composicoes/<id>/creditos/` | EDIT |  |
| composições | `composicoes/<id>/creditos/<id>/remover/` | EDIT |  |
| composições | `composicoes/<id>/letra/completa/` | VIEW |  |
| composições | `composicoes/<id>/letra/` | EDIT |  |
| composições | `composicoes/<id>/letra/ordem/` | EDIT |  |
| composições | `composicoes/<id>/letra/secoes/` | EDIT |  |
| composições | `composicoes/<id>/letra/secoes/<id>/ (ver, editar, remover, duplicar)` | EDIT |  |
| arquivos | `composicoes/<id>/arquivos/` | MANAGE_FILES |  |
| arquivos | `composicoes/<id>/arquivos/<id>/versoes/` | MANAGE_FILES |  |
| arquivos | `composicoes/<id>/arquivos/<id>/excluir/` | MANAGE_FILES |  |
| arquivos | `midia/arquivo/<id>/` | VIEW | na composição do arquivo |
| versões | `composicoes/<id>/versoes/` | CREATE_VERSION |  |
| versões | `composicoes/<id>/versoes/<n>/restaurar/` | CREATE_VERSION |  |
| versões | `composicoes/<id>/versoes/<n>/` | VIEW |  |
| versões | `composicoes/<id>/versoes/comparar/` | VIEW |  |
| lixeira | `lixeira/` | papel `owner` | **mudou:** filtrava por `created_by`; agora segue o papel, também para os arquivos |
| lixeira | `lixeira/<tipo>/<id>/restaurar/ e /excluir/` | RESTORE | a exclusão definitiva usa a mesma ação (DA-037) |
| busca | `busca/` | visible_to | ganhou projetos |
| mídia | `midia/imagem/<tipo>/<id>/` | login | capa de projeto: `visible_to` |
| perfis | `artistas/..., vinculos/...` | regra própria | `profiles/permissions.py` (docs/permissoes.md §5): membro ou responsável do perfil; sem mudança |
| perfis | `participantes/...` | regra própria | só quem cadastrou (DA-027, DA-053); sem mudança |

## Rotas novas

| Área | Rota | Ação ou regra | Observação |
|---|---|---|---|
| projetos | `projetos/` | visible_to |  |
| projetos | `projetos/novo/` | login |  |
| projetos | `projetos/<id>/` | VIEW |  |
| projetos | `projetos/<id>/editar/` | EDIT |  |
| projetos | `projetos/<id>/excluir/` | TRASH |  |
| projetos | `projetos/<id>/composicoes/` | EDIT no projeto + TRANSFER na composição | DA-049 |
| projetos | `projetos/composicoes/<id>/tirar/` | EDIT nos dois, ou TRANSFER na composição | DA-049 |
| projetos | `compartilhar/<alvo>/<id>/convidar/` | MANAGE_MEMBERS | papel limitado por `manageable_roles` |
| projetos | `compartilhar/<alvo>/<id>/convites/<id>/ (reenviar, cancelar)` | MANAGE_MEMBERS | idem |
| projetos | `compartilhar/<alvo>/<id>/membros/<id>/ (papel, remover)` | MANAGE_MEMBERS | idem |
| projetos | `compartilhar/<alvo>/<id>/transferir/` | TRANSFER |  |
| projetos | `compartilhar/<alvo>/<id>/sair/` | VIEW | só o próprio membership; `owner` recusado |
| projetos | `convites/<token>/` | token | aceitar e recusar exigem login com o mesmo e-mail |
| projetos | `gerenciados/ e /<artista>/` | vínculo ativo | composições só com `can_view_compositions` |

## Onde ainda aparece `created_by`

Só como registro de autoria (composição, anexo, participante) e na regra própria dos participantes.
Nenhum acesso a composição, arquivo ou versão depende dele.
