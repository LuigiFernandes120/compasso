# Permissões — regras e matriz

Fonte única de verdade para a implementação em `apps/projects/permissions.py`. Qualquer verificação de acesso em views, templates, selectors ou serviços passa por essa API.

## 1. Dois níveis

1. **Funções criativas** (no `Profile`, várias por usuário): `artist`, `composer`, `producer`, `manager`. Servem para identificar a pessoa e filtrar/convidar. **Não concedem acesso a nada por si só.**
2. **Papel de acesso** (em cada composição e em cada projeto/coleção), via `Membership`:
   `owner` > `admin` > `editor` > `commenter` > `viewer`.

Há ainda o **administrador da plataforma** (`is_staff`/`is_superuser`), que usa o Django Admin e **não** enxerga conteúdo de composições pelo app (só pelo Admin, para suporte). No Admin, o conteúdo das pessoas é **somente leitura**; as exceções são a moderação de perfis públicos e, para superusuários, a lixeira de composições (com registro no histórico). A equipe só ativa e desativa contas; só superusuários mudam acessos e leem o histórico (DA-138).

## 2. Papel efetivo

`effective_role(user, obj)` devolve o **maior** entre:
- o papel direto do usuário na composição (`Membership` da composição);
- o papel do usuário no projeto/coleção que contém a composição, se houver;
- `viewer` se o usuário for **gerente vinculado** (`ManagerLink` ativo com `can_view_compositions`) a um perfil artístico associado à composição;
- nenhum (→ 404).

Participantes com conta que constam em divisão de direitos **não** ganham acesso à composição, apenas aos próprios dados de direitos/receitas (seção 5).

## 3. Matriz de ações sobre uma composição

| Ação | owner | admin | editor | commenter | viewer |
|---|:-:|:-:|:-:|:-:|:-:|
| Ver composição, letra, arquivos, versões, tarefas | ✔ | ✔ | ✔ | ✔ | ✔ |
| Comentar | ✔ | ✔ | ✔ | ✔ | — |
| Editar metadados e letra | ✔ | ✔ | ✔ | — | — |
| Enviar/remover arquivos | ✔ | ✔ | ✔ | — | — |
| Criar/restaurar versão | ✔ | ✔ | ✔ | — | — |
| Mudar etapa do workflow | ✔ | ✔ | ✔ | — | — |
| Criar/editar/excluir tarefas | ✔ | ✔ | ✔ | — | — |
| Mudar status das **próprias** tarefas atribuídas | ✔ | ✔ | ✔ | ✔ | — |
| Ver divisão de direitos | ✔ | ✔ | ✔ | — | — |
| Editar divisão de direitos | ✔ | ✔ | — | — | — |
| Ver financeiro/receitas da composição | ✔ | ✔ | — | — | — |
| Lançar receitas e registrar pagamentos | ✔ | ✔ | — | — | — |
| Convidar/remover membros e alterar papéis | ✔ | ✔* | — | — | — |
| Excluir comentário de outra pessoa | ✔ | ✔ | — | — | — |
| Enviar para a lixeira | ✔ | — | — | — | — |
| Restaurar da lixeira, transferir propriedade | ✔ | — | — | — | — |

\* `admin` só gerencia `editor`, `commenter` e `viewer`. Só o `owner` cria/remove `admin` ou altera o `owner`.

Sempre existe **exatamente um** `owner` por composição e por projeto.

## 4. Projetos/coleções

Mesma matriz, aplicada ao projeto (ver, editar nome/descrição, gerenciar membros, lixeira). Quem tem papel no projeto tem o **mesmo papel** em todas as composições dele (papel efetivo = maior entre projeto e direto). Remover uma composição do projeto não apaga memberships diretos. Como o papel é herdado, colocar uma composição num projeto exige ser `owner` dela (DA-049).

## 5. Exceções e visões específicas

- **Direitos e receitas próprios:** usuário vinculado a um `Participant` presente numa `RightsShare` pode ver **suas próprias** participações, receitas e pagamentos, e pode **aceitar/recusar** a própria participação — mesmo sem papel na composição. Os eventos de direitos na atividade seguem “Ver divisão de direitos” (DA-098).
- **Financeiro de projeto:** despesas/orçamento/receitas de um projeto ou lançamento: apenas `owner` e `admin`. Despesas pessoais: apenas o próprio usuário e o gerente vinculado com `can_view_finance` **que ele autorizou**; cada membro decide por si, para cada gerente (DA-156). No lançamento, isso quer dizer o `owner` do perfil artístico: o `member` não vê (DA-111). O gerente não abre comprovantes (DA-116).
- **Gerente (`ManagerLink`):** o artista concede flags — `can_view_compositions`, `can_view_metrics`, `can_view_finance`. Tudo **somente leitura**. As receitas aparecem no relatório com `can_view_finance`; a aba da música pede também `can_view_compositions` (DA-106). O vínculo precisa ser aceito pelo gerente e pode ser revogado pelo artista a qualquer momento.
- **Perfil artístico:** membros com papel `owner` ou `member` (ver modelo de dados). Só `owner` edita o perfil, define o que é público e gerencia vínculos com gerentes.
- **Lançamentos:** o papel vem do perfil artístico do lançamento (`apps/releases/permissions.py`). `member` vê e edita; `owner` também exclui, restaura e desfaz um lançamento publicado; o gerente com `can_view_compositions` só vê. Só entra na tracklist uma composição que a pessoa pode ver. Artistas participantes (feat.) não dão acesso a ninguém (DA-067 a DA-072).
- **Métricas:** ver métricas de uma composição exige ao menos `viewer` na composição; ver métricas do artista exige ser membro do perfil artístico ou gerente com `can_view_metrics`. Editar/importar métricas: `editor`+ na composição, ou `owner` do perfil artístico. No código: `Action.VIEW`/`Action.EDIT` na composição e `ArtistAction.VIEW_METRICS`/`EDIT_METRICS` no perfil (`apps/profiles/permissions.py`); a lista de métricas visíveis vem de `apps.streaming.selectors.entries_visible_to` (DA-073, DA-077). Um lote de importação só é visto por quem o enviou, mesmo que outros editem as mesmas músicas (`imports_of`).
- **Lixeira:** itens em lixeira ficam invisíveis para todos exceto o `owner`, na tela “Lixeira”.

## 6. API que o agente deve implementar (fase 07)

```python
# apps/projects/permissions.py
class Action(StrEnum): VIEW, COMMENT, EDIT, MANAGE_FILES, CREATE_VERSION, CHANGE_STAGE,
    MANAGE_TASKS, UPDATE_OWN_TASK, VIEW_RIGHTS, EDIT_RIGHTS, VIEW_FINANCE, EDIT_FINANCE,
    MANAGE_MEMBERS, MODERATE_COMMENTS, TRASH, RESTORE, TRANSFER

def effective_role(user, obj) -> Role | None
def can(user, action, obj) -> bool
def require(user, action, obj) -> None   # lança Http404 se não pode ver; PermissionDenied se pode ver mas não agir

# Modelos cujo papel não vem de Membership (fase 10: Release; fase 11: ArtistProfile)
def register_policy(model, *, view, allowed_actions) -> None

# QuerySets
Composition.objects.visible_to(user)     # já aplica papel efetivo, lixeira e gerente
Project.objects.visible_to(user)
Release.objects.visible_to(user)
```

Na **fase 04** (anterior à colaboração) a mesma API já existe com regra provisória “somente o criador é `owner`”; a fase 07 apenas amplia a implementação, sem mudar quem a chama.

## 7. Testes de permissão (obrigatórios na fase 07)

Teste parametrizado cobrindo **toda a matriz da seção 3** (5 papéis × ações), mais: herança por projeto, maior papel vence, gerente com e sem flags, usuário sem vínculo recebe 404, tentativa de editar como `viewer` recebe 403, `admin` não consegue promover a `admin` nem alterar o `owner`, transferência de propriedade mantém exatamente um `owner`.
