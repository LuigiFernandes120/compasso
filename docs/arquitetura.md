# Arquitetura

O Compasso é um monólito Django: um processo, um banco PostgreSQL e páginas montadas no servidor. O HTMX troca pedaços da página sem recarregá-la. Não há API, fila nem etapa de build. Os motivos dessas escolhas estão em [`decisoes.md`](decisoes.md).

## Camadas

```mermaid
flowchart LR
    B[Navegador] -->|GET, POST, HTMX| V[views.py]
    V --> F[forms.py]
    V -->|escrever| S[services.py]
    V -->|ler| Q[selectors.py]
    V --> T[templates]
    S --> P[permissions]
    Q --> P
    S --> M[models.py]
    Q --> M
    M --> D[(PostgreSQL)]
```

| Camada | O que faz | O que não faz |
|---|---|---|
| `views.py` | Lê a requisição, chama o formulário, o serviço ou o selector e escolhe o template | Regra de negócio, comparação de papéis |
| `forms.py` | Valida o que veio da tela | Gravar com regra de negócio |
| `services.py` | **Escreve**: confere a permissão, aplica a regra, grava numa transação, registra a atividade e avisa | Montar HTML |
| `selectors.py` | **Lê**: consultas já restritas ao que a pessoa pode ver, sem N+1 | Gravar |
| `models.py` | Estrutura e restrições do banco (`CheckConstraint`, `UniqueConstraint`) | Conhecer a requisição |

A permissão é conferida no serviço, mesmo que a view já tenha conferido: um comando ou outro serviço que o chame segue a mesma regra. As regras que o banco consegue garantir também estão nele, como "exatamente um alvo" e "sem valor negativo".

## Apps

```mermaid
flowchart BT
    core
    projects --> core
    profiles --> core
    compositions --> projects
    compositions --> profiles
    workflow --> compositions
    releases --> compositions
    releases --> workflow
    streaming --> compositions
    streaming --> releases
    rights --> compositions
    rights --> streaming
    finance --> rights
    finance --> releases
    notifications --> workflow
    notifications --> releases
    accounts --> finance
```

O diagrama mostra o sentido principal; ligações indiretas foram omitidas. Três pontos fogem dele de propósito:

- **`core` olha para cima** no painel inicial, no Admin e no `seed_demo`, que reúnem dados de todos os apps.
- **`accounts` conhece todos**, porque exportar e excluir a conta passam por tudo o que a pessoa tem.
- **`events` de `notifications` é importado por quem avisa** (`projects`, `workflow`, `rights`, `profiles`). Os serviços chamam funções diretas, sem sinais, para que o aviso apareça na leitura do código.

Para um app de baixo não importar um de cima, os de cima se **registram** na inicialização (`AppConfig.ready`):

| Registro | Onde | Quem usa |
|---|---|---|
| Abas da composição | `compositions/tabs.py` | workflow, streaming, rights |
| Regras de permissão | `projects/permissions.py` | releases, finance, profiles |
| Imagens protegidas | `core/media.py` | profiles, projects, releases |
| Itens da lixeira | `core/trash.py` | todo app com exclusão lógica |
| Alvos de comentário | `projects/services.py` | compositions, workflow |
| Busca global | `core/search.py` | profiles, compositions |

## Permissões

Tudo passa por `apps/projects/permissions.py`; a matriz completa está em [`permissoes.md`](permissoes.md).

```mermaid
flowchart TD
    A[Usuário pede uma ação sobre um objeto] --> B[Papel efetivo: o maior entre os três]
    B --> C[Papel direto na composição]
    B --> D[Papel herdado do projeto]
    B --> E[Leitura liberada ao empresário]
    C & D & E --> F{Pode ver?}
    F -->|não| G[404: não revela que existe]
    F -->|sim| H{Pode fazer?}
    H -->|não| I[403]
    H -->|sim| J[Executa]
```

A regra existe em duas formas, que mudam juntas: `effective_role`, para um objeto, e `visible_q`, para filtrar consultas. Testes comparam as duas.

## Uma requisição HTMX

Exemplo: acrescentar uma seção à letra.

```mermaid
sequenceDiagram
    participant N as Navegador
    participant V as View
    participant S as Serviço
    participant B as Banco
    N->>V: POST /composicoes/7/letra/secoes/ (HX-Request, X-CSRFToken)
    V->>V: valida o formulário
    V->>S: add_section(composição, ..., by=usuário)
    S->>S: confere a permissão
    S->>B: grava a seção e a atividade (transação)
    S-->>V: seção criada
    V-->>N: só o trecho de HTML (partials/)
    N->>N: troca o alvo, sem recarregar
```

- O token CSRF vai no `hx-headers` do `<body>`, então vale para toda requisição HTMX.
- Com erro de validação, a resposta é o mesmo trecho com as mensagens.
- Um evento no cabeçalho `HX-Trigger` avisa outras partes da página que precisam se atualizar.
- Os avisos (`notifications`) são criados depois do commit: se a transação falhar, ninguém é avisado de algo que não aconteceu.

## Mídia

- Os arquivos ficam em `MEDIA_ROOT`, fora do repositório, com nome sorteado. O nome original só existe no banco.
- `MEDIA_ROOT` nunca tem URL própria. Cada arquivo sai por uma view, que confere login e permissão; o áudio aceita `Range`, para avançar no player.
- As fotos são regravadas pelo Pillow: menores e sem metadados, como a localização.
- As únicas imagens sem login são as da página pública de um artista, e só dos blocos que ele liberou (`/midia/publico/`).
- Ao apagar um registro de vez, um sinal remove o arquivo depois do commit. `check_media_orphans` lista o que sobrou no disco por alguma falha.

## Exclusão

- **Lixeira:** excluir preenche `deleted_at`. O manager padrão (`objects`) esconde o item; `all_objects` mostra tudo.
- **30 dias:** a pessoa restaura em `/lixeira/`. Depois disso, `purge_trash` apaga de vez, com arquivos e filhos.
- **`delete()` é lógico; `hard_delete()` apaga.** O nome diferente evita apagar por engano.
- **Contas não são apagadas:** viram um registro anônimo, para manter o histórico dos colaboradores ([`lgpd.md`](lgpd.md)).

## Dinheiro

Todo valor é `Decimal`, e a divisão usa o método do maior resto (`rights/allocation.py`): a soma das partes é sempre igual ao total, até o centavo. Testes de propriedade (`hypothesis`) conferem isso com valores aleatórios.

## Testes

Cada app tem os seus em `apps/<app>/tests/`. Em `tests/` ficam os transversais:

| Arquivo | O que garante |
|---|---|
| `test_idor_sweep.py` | Toda rota com argumento, aberta por quem não devia; uma rota nova fora da tabela falha |
| `test_protected_urls.py` | Visitante vai para o login |
| `test_csrf.py` | Nenhum formulário sem token, nenhuma view isenta |
| `test_smoke.py` | Com os dados de demonstração, todas as telas abrem |
| `test_performance.py` | Máximo de consultas por tela |
| `test_seed_demo.py` | O comando cobre tudo e não duplica |
| `test_docs.py` | Diagrama ER em dia, modelos descritos e links válidos |
