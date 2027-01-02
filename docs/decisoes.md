# Registro de decisões

Todas as respostas do questionário (blocos 1 a 23) estão consolidadas aqui. O agente consulta este arquivo para resolver dúvidas e **acrescenta** suas próprias decisões na seção final. Referências `Qn` = número da pergunta do questionário.

## A. Produto e escopo (Q1–Q4)

| ID | Decisão |
|---|---|
| D-001 | Público: todos (artistas independentes, compositores, produtores/estúdios, gravadoras/selos). |
| D-002 | Plataforma colaborativa **e** individual: cada usuário gerencia sua carreira e também colabora com outros. |
| D-003 | Diferencial: centralizar toda a produção musical em um só lugar + organizar projetos e colaborações. |
| D-004 | Natureza: projeto acadêmico/portfólio. Local apenas; sem deploy. |

## B. Usuários e colaboração (Q5–Q8, Q32–Q38)

| ID | Decisão |
|---|---|
| D-010 | Tipos: Administrador da plataforma, Artista, Compositor, Produtor, Empresário/manager. O administrador usa o **Django Admin personalizado** (gerenciar usuários, métricas gerais, moderar perfis públicos). |
| D-011 | Um usuário pode ter várias funções (campo `Profile.functions`). Funções não concedem acesso. |
| D-012 | Acesso por **papel por composição/projeto**: owner, admin, editor, commenter, viewer (Q32 B, Q33 A). Matriz em `docs/permissoes.md`. |
| D-013 | Convites **por e-mail com link (token)**, inclusive para quem não tem conta. Em desenvolvimento o e-mail sai no console. Validade de 7 dias. |
| D-014 | Perfis públicos: URL amigável `/a/<slug>/`, visíveis sem login, conteúdo controlado pelo usuário bloco a bloco; discografia mostra **só lançamentos publicados**. |
| D-015 | Manager vê somente o que o artista liberar (flags no `ManagerLink`). Somente leitura. |
| D-016 | Autenticação: login por **e-mail**, cadastro aberto, recuperação de senha por e-mail, **sem 2FA**. |
| D-017 | Existe **Perfil artístico** separado do usuário (solo ou banda, com vários membros). Métricas, lançamentos, perfil público e vínculo com manager ficam no perfil artístico (Q75 B). |
| D-018 | Pessoas sem conta (intérprete, músico, produtor, titular de direitos) = **Participant** (nome + e-mail opcional), vinculável a uma conta depois (Q76 A). Sem CPF. |
| D-019 | A unidade principal é a **composição**. **Projeto** é uma coleção opcional que agrupa composições e compartilha membros (Q74 C). |

## C. Composições, arquivos e versões (Q9–Q13, Q39–Q43, Q77–Q79)

| ID | Decisão |
|---|---|
| D-020 | Campos da composição: título, letra (seções), gênero, data de criação, compositor(es)/intérprete(s)/produtor(es) via `Credit` e `artist_profiles`, tom, BPM (20–300), status, arquivos, **ISRC, idioma, tags, letra explícita, notas e referências**. “Views” é **métrica de streaming** por plataforma (D-043), não campo fixo. |
| D-021 | Letra por **seções** com tipos pré-definidos (intro, verso, pré-refrão, refrão, ponte, outro), reordenáveis e repetíveis. Cifras ficam para depois. |
| D-022 | **Status** (rascunho, em andamento, finalizada, arquivada) é separado da **etapa** do workflow (Q77 A). |
| D-023 | Gênero: lista pré-definida editável pelo admin + **tags livres**. Tom: lista (nota + maior/menor). |
| D-024 | Anexos: MP3, WAV, PDF, imagens, ZIP. Limite **100 MB** por arquivo. Categorias: demo, instrumental, stem, master, capa, documento, projeto de DAW. Player HTML5 no navegador; forma de onda **depois** (backlog). |
| D-025 | Versionamento de **letra, metadados e arquivos**; versões **manuais com nota**; comparação lado a lado; restaurar (cria nova versão). Cada upload de arquivo vira uma versão do anexo. |
| D-026 | Comentários em música, tarefa e arquivo. Marcação de tempo no áudio **depois**. Log de atividades **sim**. |
| D-027 | Exclusão lógica (**lixeira de 30 dias**) com restauração. Se o proprietário sair da plataforma, a propriedade é **transferida** para outro membro. |

## D. Workflow, tarefas, notificações (Q14–Q16, Q44–Q48, Q80–Q84)

| ID | Decisão |
|---|---|
| D-030 | 9 etapas **fixas**: ideia inicial, composição, pré-produção, gravação, edição, mixagem, masterização, finalizada, lançada. Pode pular e voltar; Editor ou acima altera; histórico com data guardado. |
| D-031 | Tarefa: título, descrição, responsável, prazo, prioridade, status (a fazer/em andamento/concluída), etapa relacionada, comentários. Visualização em **lista e Kanban** (arrastar e soltar). |
| D-032 | Notificações **somente dentro do sistema** (sino). Eventos: tarefa atribuída, prazo próximo (2 dias), tarefa concluída, convite, comentário, mudança de etapa. Prazos via **comando Django agendado** (`check_deadlines`), sem Celery/Redis. |
| D-033 | **Calendário** com prazos de tarefas e datas de lançamento. |
| D-034 | Home pós-login: músicas em andamento, minhas tarefas pendentes, próximos prazos, notificações recentes, resumo de métricas, próximos lançamentos. |
| D-035 | Busca global (músicas, projetos, lançamentos, pessoas); filtros por status/etapa/gênero/tag; ordenação e paginação. Busca insensível a acentos (`unaccent`). |
| D-036 | Navegação: **barra lateral fixa** + topo com busca, notificações, tema e perfil. |
| D-037 | Onboarding curto no primeiro acesso: escolher funções, criar perfil artístico (opcional), ver primeiros passos. |

## E. Streaming, dashboard e lançamentos (Q17–Q21, Q49–Q54, Q88–Q89)

| ID | Decisão |
|---|---|
| D-040 | Plataformas: Spotify, YouTube Music, Apple Music, Deezer, Amazon Music, SoundCloud. |
| D-041 | Dados via **registro manual + importação CSV/Excel** agora; **estrutura de provedores por plataforma preparada** (interface), sem integração real (as APIs públicas geralmente não expõem streams por faixa; verificar em fase futura). |
| D-042 | Métricas do artista: ouvintes mensais, seguidores. Da música: streams, views, curtidas, salvamentos, compartilhamentos. **Cidades/países ficam fora** (backlog). Inclui evolução temporal e comparação entre músicas. |
| D-043 | Valor registrado é o **valor do período** (não acumulado). Granularidade padrão **mensal**; o modelo aceita também dia e semana (`granularity`), e os gráficos só mostram a granularidade escolhida, sem interpolar. |
| D-044 | Importação: **template próprio** com modelo para baixar; mapeamento de colunas, pré-visualização, relatório de erros por linha; cada importação é um **lote com desfazer**. Valor duplicado (mesmo item/plataforma/métrica/período) é **substituído** com aviso na pré-visualização. |
| D-045 | Dashboard com Chart.js; filtros: período, plataforma, música, lançamento; exportação **CSV**. |
| D-046 | Lançamento: tipo (single/EP/álbum), tracklist, data, capa, UPC, distribuidora (texto), status (planejado/agendado/lançado), links por plataforma, participações. Marcar “lançado” leva as músicas à etapa **Lançada**. |

## F. Direitos, royalties e finanças (Q22–Q24, Q55–Q57, Q85–Q87)

| ID | Decisão |
|---|---|
| D-050 | Duas divisões independentes por composição: **autoral** (letra/melodia) e **fonograma** (gravação), cada uma somando 100%. Papel dentro da divisão, aceite de cada colaborador, histórico. |
| D-051 | Divisão **por composição/faixa**; mudanças valem **a partir de uma data** (`effective_from`); receitas antigas mantêm a divisão da época. |
| D-052 | Receita lançada **manualmente** (por faixa, plataforma e período). Informar **bruto, taxa da distribuidora e impostos**; divide-se o **líquido**. O tipo da receita (`master`/`publishing`) define a divisão aplicada. |
| D-053 | Cálculo automático da parte de cada colaborador pelo **método do maior resto** (soma exata). Pagamento: pendente/pago, data, comprovante opcional. |
| D-054 | Moeda: **BRL e USD**, com cotação informada manualmente. |
| D-055 | Financeiro geral: escopo **pessoal e por projeto/lançamento**; categorias **fixas** (estúdio, produtor, divulgação, videoclipe, equipamento, outros); orçamento previsto × realizado por lançamento; financeiro de projeto compartilhado visível só para owner/admin. Relatórios: saldo, gastos por categoria, por período e retorno por lançamento. |

## G. Interface (Q25–Q27, Q58–Q60, Q83)

| ID | Decisão |
|---|---|
| D-060 | Estilo C: profissional, mistura gerenciamento de projetos com identidade musical. Tema claro **e** escuro com alternância. Apenas desktop. |
| D-061 | Bootstrap 5.3 + CSS próprio + HTMX. Identidade definida pelo plano: violeta/azul-marinho/menta (AGENTS.md §4). |
| D-062 | Interface em pt-BR, código em inglês, textos com `gettext`. Datas `dd/mm/aaaa`, moeda `R$`. |

## H. Arquitetura, qualidade e ambiente (Q28–Q31, Q61–Q66, Q90–Q94)

| ID | Decisão |
|---|---|
| D-070 | Stack: Python, Django, PostgreSQL, HTML5, CSS3, JavaScript, Bootstrap, Django ORM. Frontend com Django Templates (sem API REST agora). |
| D-071 | Execução somente local; arquivos de música no servidor local (pasta fora do repositório, ignorada no git); **sem cota** por usuário. |
| D-072 | Arquivos servidos **somente por view autenticada** com checagem de permissão e suporte a `Range` (para busca no player). |
| D-073 | PostgreSQL via Docker Compose; Django em venv. Dependências com `uv`. |
| D-074 | 11 apps: accounts, profiles, projects, compositions, workflow, releases, streaming, rights, finance, notifications, core. |
| D-075 | Settings separados (base/dev/prod/test) + `.env`. |
| D-076 | Qualidade: pytest-django, ruff, pre-commit, **GitHub Actions** (testes + ruff a cada push), cobertura mínima **70%** com foco em regras críticas. |
| D-077 | Entrega de portfólio: comando de dados de demonstração, README, diagrama do banco, capturas de tela. |
| D-078 | LGPD: página de termos e privacidade, **exportar meus dados**, **excluir minha conta**. |

## I. Agente e processo (Q67–Q70, Q95–Q99)

| ID | Decisão |
|---|---|
| D-080 | Instruções fixas em `AGENTS.md` (com `CLAUDE.md` apontando para ele) + `docs/plano/` com um arquivo por fase. |
| D-081 | Autonomia: o agente executa a **fase inteira** (código, migrations, testes) e **para para revisão** ao final. |
| D-082 | Fases pequenas, cada uma com entregável testável. Ordem acordada: base → autenticação → perfis → composições/arquivos/versões → colaboração e permissões → workflow e tarefas → lançamentos → streaming/dashboard → direitos/royalties → financeiro → notificações → perfis públicos → polimento. |
| D-083 | Verificação por fase: testes, ruff, `makemigrations --check`, `manage.py check` e roteiro manual no navegador. |
| D-084 | Em ambiguidade o agente decide pela recomendação do plano e registra em `DA-xxx` (seção K). |
| D-085 | Git: GitHub, branch por fase, commits pequenos; agente commita ao fim da fase, **sem push/merge**. |
| D-086 | Documentos do plano em pt-BR; código, commits e branches em inglês. |

## J. Decisões tomadas pelo plano (campos que ficaram em aberto ou em conflito)

| ID | Decisão | Motivo |
|---|---|---|
| D-090 | Nome provisório **Compasso** (slug `compasso`). Trocar exige apenas renomear textos/templates e `README`. | Q71 sem nome informado. |
| D-091 | Sistema operacional, versão do Python e Docker **não informados**. A fase 00 detecta o ambiente e registra em `docs/ambiente.md`. Comandos do plano são dados em bash e, onde diferem, em PowerShell. | Q72 em branco. |
| D-092 | **Django 5.2 LTS** (suporte de segurança até abril/2028; a série 6.x exige Python 3.12+). Atualização para LTS posterior é opcional e fora do escopo. | Recomendação “LTS mais recente”. |
| D-093 | Fuso padrão **America/Manaus** (variável `TIME_ZONE`). | Q83 sem escolha entre A e B. |
| D-094 | Equipe: 1 pessoa, nível intermediário; comentários detalhados no código; sem prazo externo. | Q73 em branco. |
| D-095 | Agente-alvo: **Claude Code** (`CLAUDE.md` + `AGENTS.md`); instruções para Copilot/Cursor no `CLAUDE.md`. | Q95 sem escolha. |
| D-096 | Conflito Q49 (granularidade mensal) × Q50 (evolução diária/semanal/mensal): resolvido com **`granularity` no `MetricEntry`**, padrão mensal (D-043). | Atender ambos sem interpolar dados. |
| D-097 | URLs em português, nomes de URL e de código em inglês. | Coerência com D-062. |
| D-098 | Tags: modelo próprio `Tag` (sem dependência extra). Permissões por objeto: modelo próprio `Membership` + serviço (sem `django-guardian`). | Menos dependências e controle total para o portfólio. |
| D-099 | Não-resposta “aceito todas as sugestões” nas perguntas sem ⭐ (Q72, Q73, Q95) foi tratada por D-091, D-094 e D-095. | Sem ⭐ nessas perguntas. |

## K. Decisões do agente (preencher durante a execução)

Formato: `DA-NNN | fase | decisão | motivo`

| ID | Fase | Decisão | Motivo |
|---|---|---|---|
| DA-001 | 00 | *(Substituída pela DA-007.)* Docker ausente: PostgreSQL 17 **nativo** (repositório oficial PGDG), cluster `17/main` na porta **5433**, usuário/banco `compasso`. O `docker-compose.yml` continua no repositório (mesmas variáveis do `.env`, porta do host 5433) para quem tiver Docker. | Regra da tarefa 00.1 e escolha da pessoa (opção 2). A porta 5432 já é usada pelo PostgreSQL 16 do sistema. |
| DA-002 | 00 | O e-mail é gravado inteiro em minúsculas (inclusive a parte antes do `@`), com `UniqueConstraint(Lower("email"))` no banco e login que não diferencia maiúsculas. | Evita contas duplicadas por caixa; na prática os provedores não diferenciam a parte local. |
| DA-003 | 00 | `create_user` sem senha (ou com senha vazia) cria o usuário com senha inutilizável; `create_superuser` exige senha. `create_user` roda `full_clean` (e-mail inválido ou duplicado gera `ValidationError`). | A fase pedia “senha vazia/ausente tratada” sem dizer como; esta é a opção mais simples e segura. |
| DA-004 | 00 | *(Encerrada na fase 02: `LOGIN_URL = "accounts:login"`.)* `LOGIN_URL` provisório = `admin:login` até a tela de login da fase 02. | Ainda não existe tela de login própria. |
| DA-005 | 00 | Dependências de desenvolvimento em `[dependency-groups] dev` (padrão do uv), com `tool.uv.package = false`; sem `requirements/*.txt`, porque o uv está disponível. | Estrutura recomendada pelo uv para aplicações; `uv.lock` versionado. |
| DA-006 | 00 | A cobertura (`[tool.coverage.run]`) ignora `migrations/` e `tests/`, com medição de ramos ligada. | Medir só o código de produção. |
| DA-007 | 00 | Substitui a DA-001: a pessoa instalou o Docker e autorizou o uso. O banco é o PostgreSQL 17 via Docker Compose, como prevê a stack, na porta **5433** do host, ligada só a `127.0.0.1`. O PostgreSQL 17 nativo não foi instalado. | Volta ao plano original (D-073); a porta 5432 continua ocupada pelo PostgreSQL 16 do sistema; banco fora do alcance da rede local. |
| DA-008 | 01 | `TimeStampedModel` e `SoftDeleteModel` são bases independentes: um modelo com lixeira declara as duas. `obj.delete()` e `queryset.delete()` fazem exclusão **lógica**; apagar de verdade só com `hard_delete()`, de nome explícito. O registro da lixeira (`core.trash.registry`) nega tudo por padrão: sem regra do app, ninguém vê nem restaura pela tela. | Evita apagar dados por engano (o `delete()` do Admin e de relacionamentos também vai para a lixeira) e mantém a permissão com o app dono do modelo. |
| DA-009 | 01 | Tema: um script mínimo **inline** no `<head>` (`templates/partials/theme_init.html`) aplica o tema antes da primeira pintura; `static/js/theme.js` (com `defer`) cuida do seletor, da preferência do sistema e do evento `themechange`. O seletor é um menu com três opções (claro, escuro, automático), e o ícone mostra a escolha atual. | A tarefa pede `theme.js` **e** script inline: um arquivo externo não roda antes da pintura. Três opções cobrem os três valores do `localStorage` (`light`, `dark`, `auto`). |
| DA-010 | 01 | Nomes de rota previstos no menu: `compositions:list`, `projects:list`, `workflow:task_list`, `releases:list`, `streaming:dashboard`, `rights:overview`, `finance:overview`, `notifications:calendar`, `core:trash`. Se uma fase futura usar outro nome, ajusta-se só `apps/core/navigation.py`. | O menu precisa de um nome por item e as fases futuras ainda não foram detalhadas; a omissão automática de rotas inexistentes torna o ajuste trivial. |
| DA-011 | 01 | Bibliotecas de front-end vindas dos **tarballs oficiais do registro npm**, sem modificação, incluindo os `.map` que os arquivos referenciam. `static/vendor/` fica fora dos hooks do pre-commit e marcado `-text -diff` no `.gitattributes`; um teste recalcula os SHA-256 de `VERSIONS.md`. | Os hooks `end-of-file-fixer`/`trailing-whitespace` alterariam os arquivos minificados e invalidariam os hashes. Os mapas evitam pedidos 404 nas ferramentas do navegador. |
| DA-012 | 01 | Formatação: `money` → `R$ 1.234,56` e `US$ 1.234,56` (sempre no padrão brasileiro), negativo `-R$ 10,00`, vazio ou inválido `—`, arredondamento comercial (`ROUND_HALF_UP`); um `float` recebido é convertido via `str`, nunca `Decimal(float)`. `date_br` converte datas com hora para o fuso local. Mantido o `query_string` próprio pedido pela fase (o Django 5.2 tem `{% querystring %}`, que pode substituí-lo no futuro). | D-062 e AGENTS.md §4 (nunca float); a interface é só pt-BR. |
| DA-013 | 01 | Elementos de fases futuras ficam visíveis mas inativos: a busca do topo é desativada até existir a rota `core:search`; o sino é um botão desativado; Termos e Privacidade aparecem como texto até existirem `core:terms`/`core:privacy`; "Criar conta" fica desativado até existir `accounts:signup`. Entrar e sair usam as telas do Admin (DA-004), escolhidas pelo context processor, que passa a usar `accounts:logout` quando ela existir. | Layout completo desde já, sem links quebrados e sem antecipar funcionalidades de outras fases. |
| DA-014 | 01 | `/` é uma só rota com dois templates: `core/landing.html` (visitante, sobre `public_base.html`) e `core/dashboard.html` (logado). O menu lateral não aparece para visitantes. Abaixo de 992 px a barra lateral vira painel deslizante (`offcanvas-lg` do Bootstrap). | Mesmo endereço para todos, sem redirecionamento; as telas do menu exigem login; o comportamento estreito vem pronto do Bootstrap, sem trabalho extra com mobile. |
| DA-015 | 01 | `purge_trash` usa uma transação **por modelo**: se registros protegidos (`PROTECT`) impedirem o expurgo de um modelo, nada dele é apagado, o erro aparece no `stderr` e os demais modelos seguem. `icontains_unaccent` com termo vazio devolve o queryset sem filtro. | Falha parcial previsível e visível; busca vazia mostra tudo, como as listas esperam. |
| DA-016 | 02 | Limite de tentativas de login guardado no cache do Django (`LocMemCache`, configurado em `base.py`), por par **e-mail normalizado + IP** (`REMOTE_ADDR`, sem ler `X-Forwarded-For`), com janela fixa de 15 min a partir da 1ª falha; na 5ª falha bloqueia por 15 min e zera o contador; sucesso zera tudo. E-mails sem conta também são limitados. **Em produção** (vários processos/servidores) o cache precisaria ser compartilhado (Redis, Memcached ou cache em banco), senão cada processo teria seu próprio contador. | Pedido da tarefa 02.4; sem dependências. O par evita bloquear a conta de alguém só sabendo o e-mail e evita bloquear uma rede inteira; ignorar `X-Forwarded-For` impede burlar o limite trocando o cabeçalho. |
| DA-017 | 02 | No cadastro e nas configurações o **nome completo é obrigatório**, embora o campo do modelo continue opcional. Após o cadastro a pessoa já entra logada (sem confirmação de e-mail). | O nome identifica a pessoa para colaboradores; o modelo segue opcional para contas criadas pelo Admin e para a anonimização da fase 19. D-016 não prevê confirmação de e-mail. |
| DA-018 | 02 | Caminhos de conta **em pt-BR**, por decisão da pessoa na revisão: `/conta/cadastro/`, `/conta/entrar/`, `/conta/sair/`, `/conta/senha/redefinir/...` (o marcador interno do Django vira `nova-senha`), `/conta/senha/alterar/...`, `/conta/configuracoes/` e `/conta/configuracoes/email/...`. O critério "`GET /conta/logout/` → 405" passa a valer para `GET /conta/sair/`. | A fase 02 listava caminhos em inglês; a pessoa preferiu seguir a regra geral do projeto (AGENTS.md §4, D-097). Os nomes de rota (`accounts:logout` etc.) não mudaram. |
| DA-019 | 02 | O "sinal de último login" é o receptor `update_last_login` que o próprio Django conecta ao `user_logged_in`; não foi criado um receptor duplicado. O Admin mostra `last_login` na lista e a ação "Desativar usuários selecionados" ignora a conta de quem a executa. | Evita gravar o mesmo campo duas vezes; o comportamento é coberto por teste. Impede o administrador de se trancar fora do Admin. |
| DA-020 | 02 | Login: mensagem única "E-mail ou senha incorretos." também para **conta desativada** (o `ModelBackend` não autentica inativos). Links de redefinição valem **24 h** (`PASSWORD_RESET_TIMEOUT`), e a tela de "e-mail enviado" é a mesma exista ou não a conta. | Não revelar quais e-mails têm conta nem o estado da conta; 24 h reduz a janela de uso de um link vazado (o padrão do Django é 3 dias). |
| DA-021 | 02 | Pedidos de "esqueci a senha" limitados a **5 por hora por IP** (bloqueio de 1 hora), contando qualquer e-mail digitado; e-mail inválido não conta. Implementado com a mesma mecânica do login (`throttle.RateLimit`, instâncias `LOGIN` e `PASSWORD_RESET`). | Ideia do backlog aprovada pela pessoa. A chave é só o IP porque o objetivo é limitar quem dispara e-mails; a resposta continua sem revelar quais e-mails têm conta. |
| DA-022 | 02 | Troca de e-mail da conta: pede o e-mail novo **e a senha atual**; envia ao endereço novo um link assinado (`django.core.signing`, 24 h) com conta, e-mail antigo e novo; a confirmação exige estar logado na mesma conta, mostra um resumo no GET e só troca no **POST**; o endereço antigo recebe um aviso. Sem tabela nova: o link deixa de valer quando o e-mail da conta muda (uso único). | Ideia do backlog aprovada pela pessoa. A senha impede que uma sessão aberta seja usada para tomar a conta; o POST evita que leitores de e-mail confirmem sozinhos ao pré-visualizar o link; o aviso ao endereço antigo permite reagir a uma troca indevida. |
| DA-023 | 03 | A branch `fase/03-perfis` foi criada a partir de `fase/02-autenticacao` (ainda não integrada na `main`), não da `main`. | A fase 02 estava revisada, mas sem merge; a fase 03 depende do login e das telas de conta. Quando a fase 02 entrar na `main`, a fase 03 segue por cima sem conflito. |
| DA-024 | 03 | O `slug` do perfil artístico é gerado só na criação (`slugify` do nome, sufixos `-2`, `-3`... contando também os perfis na lixeira; nomes reservados ganham sufixo; nome sem letras vira `artista`) e **não muda** quando o nome artístico é editado. | Mudar o slug quebraria o endereço público da fase 18 e links já compartilhados. Contar a lixeira evita colisão ao restaurar. |
| DA-025 | 03 | `ManagerLink` tem quatro estados: `pending → active → revoked` e `pending → declined`; o dono também pode cancelar um convite pendente (vira `revoked`). `declined` e `revoked` são finais; um novo convite cria outra linha. Uma restrição parcial no banco garante no máximo um vínculo **aberto** (pendente ou ativo) por artista e empresário. | O plano cita "recusa" sem nomear o estado; um estado próprio mantém o histórico (quem recusou e quando) e permite convidar de novo depois. |
| DA-026 | 03 | O assistente de onboarding fica em `apps/accounts` (`onboarding.py`, `onboarding_urls.py`, `middleware.py`), e o middleware também libera `/conta/` (logout, troca de senha e de e-mail) e `/midia/`. Pedidos HTMX recebem `204` com `HX-Redirect`. O passo 3 mostra como "em breve" os atalhos cujas telas ainda não existem. | O campo `onboarding_completed` já é da conta; liberar `/conta/` evita prender a pessoa no assistente sem conseguir sair ou mudar a senha; o `HX-Redirect` evita que um fragmento receba uma página inteira. |
| DA-027 | 03 | Cada pessoa vê e edita só os **participantes que criou** (`created_by`); a busca HTMX e a busca de perfis seguem a mesma regra. O vínculo com uma conta exige e-mail igual (sem diferenciar maiúsculas, conta ativa) e é feito pelo criador; mudar o e-mail do participante desfaz o vínculo. | É a regra mais simples e sem vazamento entre contas; a visibilidade por composição compartilhada chega nas fases 04 e 07. |
| DA-028 | 03 | A `UserFactory` dos testes cria usuários com `onboarding_completed=True`; os testes do assistente pedem um usuário pendente de forma explícita. | Sem isso, todos os testes de telas anteriores receberiam o redirecionamento do middleware. |
| DA-029 | 03 | Imagens (avatar e foto do perfil artístico) são regravadas pelo Pillow com nome UUID, sem metadados, no máximo 512 px; o formato real precisa bater com a extensão (JPG/PNG/WebP) e há limite de 40 megapixels contra "bombas" de descompressão. São servidas só a usuários logados por `/midia/imagem/<tipo>/<id>/?v=<versão>`, com um registro de tipos em `core.media`. Trocar ou remover a imagem apaga o arquivo antigo. Os campos de exibição pública (`is_public`, `show_*`) já existem no modelo, mas só ganham tela na fase 18. | Regravar a imagem descarta qualquer conteúdo escondido no arquivo enviado; o `?v=` permite cache privado longo sem mostrar foto antiga; criar os campos agora evita outra migration de dados na fase 18. |
| DA-030 | 03 | O Admin de perfis artísticos, participantes, vínculos e perfis de usuário é **somente leitura** (sem adicionar, editar ou excluir); o de perfis artísticos lista também os da lixeira. Só `Genre` é editável. | Ainda não há campos de moderação (fase 18); dados de pessoas só mudam pelas telas, que aplicam as regras de dono e membro. |
| DA-031 | 03 | Novo helper `core.forms.post_data(request)`, usado no lugar de `Form(request.POST or None)`. | Um POST vazio (ex.: nenhuma função marcada) era tratado como GET e o formulário não mostrava o erro "Escolha pelo menos uma função."; o roteiro manual pegou o caso. |
| DA-032 | 04 | `Composition` nasce **sem** o campo `project`: o modelo `Project` só existe a partir da fase 07, que acrescenta a chave por migration. `apps/projects/permissions.py` não importa modelos e concentra a regra em dois pontos que mudam juntos: `effective_role` (um objeto) e `visible_q` (consultas). | Uma chave para um modelo inexistente é impossível; a fase 07 amplia as regras sem mexer em quem chama a API. |
| DA-033 | 04 | Campos que o plano deixou em aberto: `composed_on` obrigatório, com hoje como padrão; `language` é uma lista curta (com "instrumental" e "outro"), padrão português; `isrc` é guardado sem hífens e **não** é único. | O modelo de dados não marca `composed_on` como opcional. Lista curta evita grafias diferentes do mesmo idioma. ISRC repetido entre contas não pode bloquear nem revelar o cadastro de outra pessoa. |
| DA-034 | 04 | A tabela de tags é comum a todos, mas filtros e sugestões mostram só as tags das composições que a pessoa vê. | Sugerir a lista inteira exporia palavras escritas por outras pessoas. |
| DA-035 | 04 | Alterar letra ou créditos atualiza `Composition.updated_at`; a cópia de uma seção entra logo abaixo da original; reordenar exige a lista exata das seções (senão 400, sem mudar nada). | Para quem usa "atualizada em", mexer na letra é mexer na música; aplicar uma ordem parcial deixaria a letra num estado que ninguém pediu. |
| DA-036 | 04 | Cada aba tem URL própria (`/composicoes/<id>/aba/<slug>/`): o HTMX troca só o miolo e atualiza o endereço. Só dá para creditar participantes que a própria pessoa cadastrou (DA-027). | Recarregar ou compartilhar o link mantém a aba, e as próximas fases só registram a sua em `compositions.tabs`. |
| DA-037 | 04 | Lixeira: a exclusão definitiva usa a mesma permissão de restaurar e exige digitar `EXCLUIR`, conferido no servidor. Apagar de vez um perfil artístico remove também a foto do disco. | A matriz não prevê uma ação própria; é irreversível, então um clique não basta. Sem apagar a foto, um dado pessoal ficaria órfão no disco. |
| DA-038 | 04 | O atalho "Criar sua primeira composição" do assistente conclui o primeiro acesso e abre a tela (só aceita atalhos da lista). | Como link comum, o middleware levaria a pessoa de volta ao assistente. |
| DA-039 | 05 | O limite de 100 MB é conferido em três pontos: no navegador (`uploads.js`), no `Content-Length` por um middleware **antes do CSRF** (com 1 MB de folga para o formulário, resposta 413) e no arquivo recebido. | O `CsrfViewMiddleware` lê o corpo inteiro antes da view: conferir o cabeçalho na view seria tarde demais. A checagem no navegador evita esperar um envio longo só para ser recusado. |
| DA-040 | 05 | Além do sincronismo de frame, o MP3 sem ID3 precisa ter o campo *layer* igual a III. Capas são guardadas como enviadas (sem reduzir nem tirar metadados), só conferindo se a imagem abre. | Texto em UTF-16 começa com `FF FE` e passaria pela regra do plano. A capa é material de lançamento e precisa da resolução original; só quem vê a composição a acessa. |
| DA-041 | 05 | `Range`: vários intervalos ou outra unidade são ignorados (200 com tudo); sintaxe inválida ou intervalo fora do arquivo → 416. Arquivos saem com `Cache-Control: private, no-cache`. | Segue o plano; sem cópia reaproveitada, perder o acesso à composição vale já no próximo pedido. |
| DA-042 | 05 | Excluir arquivo exige `MANAGE_FILES`; restaurar exige `RESTORE` (dono da composição). Arquivos de uma composição que está na lixeira não aparecem soltos na lixeira. O espaço usado conta também a lixeira. | Matriz de `docs/permissoes.md` §3; restaurar um arquivo de uma composição excluída não teria onde aparecer; os arquivos na lixeira ainda ocupam o disco. |
| DA-043 | 05 | `AttachmentVersion` recusa `save()` depois de criada. Os arquivos físicos são apagados por sinal `post_delete`, após o commit. `check_media_orphans` percorre todos os `FileField` do projeto. | Garante a imutabilidade no código; o expurgo é em cascata e não passa por serviço; apps futuros com arquivos já entram na conferência. |
| DA-044 | 06 | O snapshot guarda, além do conteúdo, os nomes de gênero, artistas e participantes (`labels`), que não entram na comparação. Quebras de linha são unificadas. | A versão antiga continua legível se o registro for apagado, e corrigir o nome de alguém não conta como mudança na música. |
| DA-045 | 06 | A etapa (`current_stage`) entra no snapshot e na comparação, mas **não** é reaplicada ao restaurar. | A etapa conta o andamento da produção e terá histórico próprio na fase 09; voltar a letra não desfaz a mixagem. |
| DA-046 | 06 | Ao restaurar, o que foi apagado definitivamente (gênero, artista, participante, arquivo) é pulado e listado num aviso. Restaurar uma versão igual ao estado atual é recusado. | Perder um crédito não deve impedir de recuperar a letra; sem mudança, a versão final violaria a regra de versão idêntica. |
| DA-047 | 06 | Trazer um arquivo da lixeira ao restaurar uma versão exige só `CREATE_VERSION`. Os arquivos copiados são apagados do disco se a transação falhar. | O plano (06.7) define uma permissão para a operação inteira; o disco não participa da transação do banco. |
| DA-048 | 06 | Na comparação, as seções são pareadas por conteúdo, tipo e semelhança. Só é "movida" a que mudou de ordem em relação às outras. | O snapshot não tem id de seção; comparar só a posição marcaria todas como movidas ao inserir uma intro. |
| DA-049 | 07 | Colocar uma composição num projeto exige ser **proprietário** dela (o plano pedia só `EDIT`), além de `EDIT` no projeto. Tirar exige `EDIT` nos dois, ou ser proprietário da composição. Uma composição que já está em outro projeto precisa sair dele antes. | O papel no projeto é herdado pela composição: com a regra do plano, um editor a colocaria num projeto próprio e viraria proprietário dela. |
| DA-050 | 07 | Projeto na lixeira não dá acesso herdado; ao restaurar, o acesso volta. As composições dele continuam vivas. | A lixeira torna o projeto invisível a todos menos ao proprietário; manter o acesso herdado contrariaria isso. |
| DA-051 | 07 | Convites só aparecem pelo link do e-mail: o sistema não lista "convites para você", e quem convida não vê o link. Reenviar mantém o link e renova os 7 dias. Aceitar nunca rebaixa um papel que a pessoa já tenha. | O cadastro não confirma o e-mail; listar convites pelo endereço da conta deixaria alguém se cadastrar com o e-mail de outra pessoa e aceitá-los. |
| DA-052 | 07 | Compartilhamento usa as mesmas rotas para os dois alvos (`/compartilhar/composicao\|projeto/<id>/...`). Quem não gerencia membros vê nomes e papéis, mas não os e-mails; o nome do projeto só aparece para quem o vê. | Uma implementação e um conjunto de testes; menos dados pessoais expostos. |
| DA-053 | 07 | Participantes continuam visíveis e editáveis só por quem os cadastrou (mantém a DA-027). Nas composições compartilhadas, os créditos mostram o nome, sem o e-mail. | O e-mail de um participante é dado pessoal de terceiro. |
| DA-054 | 07 | `core.media.register_image` aceita `queryset_for`, usado na capa do projeto. | Avatares e fotos são visíveis a qualquer pessoa logada, mas um projeto é privado. |
| DA-055 | 08 | Os serviços de composição, letra e créditos que não recebiam quem faz a ação passam a exigir `by`. A lixeira geral restaura pelo serviço de cada app (`restore=` no registro). | Sem ator não há registro de atividade; um argumento obrigatório impede esquecê-lo. |
| DA-056 | 08 | Alterações de letra seguidas, da mesma pessoa e com menos de 10 minutos entre elas, viram um evento só. Salvar sem mudar nada e restaurar uma versão não geram eventos por parte. | O editor salva uma seção por vez; uma revisão encheria a lista de linhas iguais. |
| DA-057 | 08 | Só lê um evento quem vê **todos** os alvos dele (composição e projeto). O resumo nunca cita e-mail nem o texto de comentários. | "Colocou a música X no projeto Y" revelaria o projeto a quem só vê a música, e vice-versa. |
| DA-058 | 08 | Nova ação `MODERATE_COMMENTS` (administrador ou proprietário) para excluir comentário alheio. O autor rebaixado a leitor ainda pode excluir o próprio, mas não editar. Comentários não vão para a lixeira. | Papéis nunca são verificados fora de `permissions.py`; `Comment` não está na lista de exclusão lógica do modelo de dados. |
| DA-059 | 08 | Cada app registra seus alvos de comentário (`register_comment_target`). Ao excluir o alvo definitivamente, um sinal apaga os comentários dele. | `projects` não precisa conhecer os outros apps, e a fase 09 só registra a tarefa; o alvo genérico não tem cascata no banco. |
| DA-060 | 08 | O painel de comentários mostra os 20 últimos, com botão para ver os anteriores. | Numa conversa interessa o fim; páginas numeradas abririam no começo. |
| DA-061 | 09 | O histórico começa na criação: `create_composition` grava a primeira `StageChange` (`from_stage` vazio). As composições antigas ganham uma entrada com a data de criação e a etapa atual. | Sem a primeira entrada, o tempo da etapa inicial não teria começo; não há registro das mudanças antigas. |
| DA-062 | 09 | Mover no Kanban envia a coluna como está na tela, que pode estar filtrada. A tarefa fica junto da vizinha visível e as ocultas mantêm o lugar. Qualquer id fora da coluna recusa tudo (400). | Exigir a coluna inteira impediria arrastar com filtro; aceitar ids desconhecidos esconderia uma tela desatualizada. |
| DA-063 | 09 | Quem não pode mover um cartão não consegue arrastá-lo. O 403 continua valendo para telas desatualizadas: o movimento é desfeito e a mensagem aparece. | Oferecer um arraste que sempre falha seria pior que não oferecê-lo. |
| DA-064 | 09 | Quem perde o acesso continua como responsável até alguém trocar, mas deixa de ver a tarefa. O responsável só é validado quando muda. | Tirar o nome em silêncio perderia a informação, e revalidar sempre impediria corrigir o título. |
| DA-065 | 09 | Restaurar tarefa da lixeira é do proprietário da composição, como nos arquivos. Criar com responsável gera dois eventos (criada e atribuída); editar e excluir tarefa não geram. | Matriz de permissões §3 e lista de eventos do plano (09.10). |
| DA-066 | 09 | "Próximos prazos" mostra tarefas de qualquer responsável nas composições visíveis. A lista de tarefas é paginada (20), o Kanban não. | O cartão ao lado já mostra só as minhas; a ordem do Kanban precisa da coluna inteira. |
| DA-067 | 10 | `can`, `require` e `allowed_actions` aceitam políticas registradas por outros apps (`register_policy`). As ações de lançamento ficam em `releases/permissions.py`, com uma a mais que o plano: `RELEASE_REVERT`. | O papel no lançamento vem do perfil artístico, e não de um `Membership`; misturar as ações quebraria a matriz em escada das composições. Desfazer um lançamento não é excluí-lo, embora hoje os dois sejam só do responsável. |
| DA-068 | 10 | O perfil artístico do lançamento não muda depois da criação. Participantes (feat.) são escolhidos entre os perfis da própria pessoa; os já associados por outro membro são mantidos. | Um membro comum poderia mover o lançamento para um perfil seu e virar responsável por ele. Listar todos os artistas do sistema exporia perfis que não são públicos. |
| DA-069 | 10 | Marcar como lançado muda as etapas com as permissões de quem marcou. As músicas sem permissão (ou na lixeira) ficam como estão e aparecem num aviso; o lançamento não é barrado. | O lançamento é um fato; não pode depender do acesso a uma faixa. Mudar a etapa sem permissão contornaria a matriz da composição. |
| DA-070 | 10 | O status anda um passo por vez, para frente ou para trás. Voltar de "lançado" não desfaz as etapas. Um lançamento agendado ou lançado não pode perder a data nem todas as faixas, e um lançado não aceita data futura. | Desfazer etapas apagaria mudanças feitas depois. Sem repetir a conferência na edição, bastaria agendar e então apagar a data. |
| DA-071 | 10 | Excluir o perfil artístico definitivamente apaga os lançamentos dele; excluir uma composição definitivamente a tira das tracklists. Com o perfil na lixeira, os lançamentos somem e voltam junto com ele. | Sem o perfil, ninguém teria acesso ao lançamento. Até a exclusão definitiva, a faixa continua no disco. |
| DA-072 | 10 | Quem vê o lançamento vê os títulos de todas as faixas; o link e a etapa só aparecem para quem vê a composição. "Presente em" lista só os lançamentos que a pessoa vê. | A tracklist faz parte do disco; o conteúdo da música continua protegido pela permissão dela. |
| DA-073 | 11 | As permissões de métricas do artista viram ações do perfil artístico (`ArtistAction.VIEW_METRICS` e `EDIT_METRICS`), registradas pela mesma `register_policy` dos lançamentos. Na composição valem `VIEW` e `EDIT`. | As telas usam um só `require` para os dois alvos, sem comparar papéis à mão. |
| DA-074 | 11 | `set_metric` devolve status, registro e valor anterior (`MetricWrite`), e não só o status. O campo `import_batch` entra na fase 12, junto com `ImportBatch`. | A importação precisa do valor anterior para desfazer uma substituição; criar a chave antes do modelo de lote obrigaria uma migration provisória. |
| DA-075 | 11 | O mês corrente é aceito inteiro, inclusive dias e semanas que ainda não chegaram; só o que começa depois do fim do mês é recusado. Uma semana pertence ao mês em que começa, e os filtros de período usam o início. | Regra literal do plano. As plataformas mostram números parciais do mês, e o registro pode ser corrigido depois. |
| DA-076 | 11 | A grade abre na primeira plataforma da lista e no último mês fechado. Campo vazio não apaga o valor gravado: a exclusão é pela linha do histórico. Salvar recarrega a página inteira. | O mês fechado é o que as plataformas já consolidaram. Apagar sem querer seria fácil demais. A recarga refaz histórico, paginação e mensagem de uma vez. |
| DA-077 | 11 | A aba de métricas do perfil artístico é só dos membros. O empresário com `can_view_metrics` lê pelo `entries_visible_to`, que o painel da fase 13 vai usar. | As abas do perfil artístico já são só dos membros; abrir uma delas exporia as outras. |
| DA-078 | 11 | O bloco "Métricas" do lançamento soma só as faixas que a pessoa vê. | Somar as outras revelaria os números de composições sem acesso. |
| DA-079 | 11 | As abas da composição ficam numa linha só, com rolagem horizontal, e a ativa é trazida à vista. | Com a décima aba (Métricas) a linha quebrava num notebook, e a fase 14 ainda acrescenta Direitos. |
| DA-080 | 12 | O lote ganha a situação `uploaded` (aguardando a escolha das colunas), além das quatro do modelo de dados. `ImportRow.raw` guarda os campos já mapeados, e não a linha original. | O arquivo precisa ficar guardado entre o envio e o mapeamento. A linha completa continua no arquivo original. |
| DA-081 | 12 | A confirmação valida tudo de novo. Se algo mudou desde a pré-visualização, ela é refeita e nada é gravado. | Gravar assim mesmo substituiria um valor sem o aviso exigido pelo D-044, ou gravaria numa música cujo acesso foi perdido. |
| DA-082 | 12 | A importação grava em lote (`lock_targets` e `write_imported`), e não com um `set_metric` por linha, com as mesmas validações e travas. | Uma planilha de 20 mil linhas faria mais de cem mil consultas; assim a confirmação leva cerca de 10 s. |
| DA-083 | 12 | Cada registro aponta para a última importação que o gravou, mesmo com valor igual; uma edição manual limpa esse vínculo. A linha guarda também a origem e o lote anteriores. | É o que permite saber se alguém mexeu depois e restaurar o estado completo. Importações sobre os mesmos dados são desfeitas da última para a primeira. |
| DA-084 | 12 | Desfazer também é recusado se a pessoa perdeu o acesso a um item ou se um registro substituído foi excluído. Um registro criado pelo lote e já excluído não impede. | Sem acesso, ela alteraria dados de outros. No último caso, o estado já é o anterior. |
| DA-085 | 12 | `1,234` é recusado. Células decimais do Excel são lidas com vírgula. | Em português a vírgula é decimal; ler o número 1,234 como "1.234" gravaria 1234. |
| DA-086 | 12 | Se `id_alvo` e o título não combinam, a linha é um erro. "Não encontrado" e "sem permissão" têm a mesma mensagem. | Um id trocado gravaria os números na música errada; separar as mensagens revelaria músicas alheias. |
| DA-087 | 12 | O menu ganha o item "Importações", e a aba Métricas, um link para importar. | O "Painel" citado no plano só chega na fase 13. |
| DA-088 | 13 | O filtro de métrica vale para os gráficos de músicas, um por vez (streams, se nada for escolhido), e para o CSV. Os cartões de streams e de música mais reproduzida são sempre por streams. | Milhões de streams e centenas de curtidas num eixo só esconderiam as curtidas. |
| DA-089 | 13 | Os filtros de música e de lançamento não mudam os números do artista na tela; no CSV, eles deixam as métricas de artista de fora. | Ouvintes e seguidores não são de uma música, e o CSV deve trazer só o que foi pedido. |
| DA-090 | 13 | Sem filtro de artista, o cartão e o gráfico de ouvintes mostram um artista só: o primeiro, por nome, com registros. | Somar artistas contaria duas vezes quem ouve os dois. |
| DA-091 | 13 | O crescimento de ouvintes compara só as plataformas com registro no primeiro e no último período. | Começar a registrar uma plataforma no meio do intervalo pareceria crescimento. |
| DA-092 | 13 | A comparação entre músicas mostra as 5 maiores dentro dos filtros, mesmo que mais de 5 sejam marcadas; a de lançamentos, os 10 maiores. | O gráfico já nasce preenchido, sem obrigar a escolher, e continua legível. |
| DA-093 | 13 | "Últimos N meses" inclui o mês corrente. Num intervalo livre, entra também o período que contém a data inicial. | O mês corrente já aceita registros (DA-075); sem isso, começar no dia 15 perderia o mês inteiro. |
| DA-094 | 13 | Mudar um filtro troca a URL sem criar uma entrada no histórico do navegador. | "Voltar" sai do painel em vez de desfazer filtros um a um, e o HTMX não guarda os números no `localStorage`. |
| DA-095 | 13 | `register` recusa provedor duplicado, a não ser com `replace=True`. | É como um provedor real toma o lugar do vazio, sem trocar um pelo outro por engano. |
| DA-096 | 14 | A unicidade por composição, tipo e data vale separadamente para `active` e `pending_acceptance` (duas restrições), e não para os dois juntos, como diz o texto da fase. | Com uma só, corrigir uma divisão ativa na mesma data seria impossível: a nova não poderia esperar aceites, e a regra de `superseded` nunca se aplicaria. A antiga vale até a nova ser aceita. |
| DA-097 | 14 | Quem administra pode retirar um envio, que volta a rascunho. | Sem isso, um titular que não responde travaria para sempre aquela data. |
| DA-098 | 14 | Os eventos de direitos na atividade só aparecem para quem tem `VIEW_RIGHTS`, e não trazem percentuais; o único nome é o de quem agiu. | Leitores e comentaristas veem a atividade, mas não os direitos. |
| DA-099 | 14 | A divisão aceita os participantes cadastrados por quem edita e os já citados nos créditos ou em outra divisão da música, sem mostrar o e-mail dos cadastrados por colegas. | Outro administrador precisa conseguir copiar e corrigir uma divisão (DA-053 mantida). |
| DA-100 | 14 | “Nova divisão” começa copiando a que vale hoje. | Mudar costuma ser ajustar poucas linhas. |
| DA-101 | 14 | Um titular com conta desativada conta como sem conta no envio. | Ele não teria como responder. |
| DA-102 | 14 | Rascunhos não aparecem em “Meus direitos”; depois de uma recusa, a participação some até o novo envio. | Um rascunho ainda não foi proposto a ninguém. As respostas ficam no histórico da aba. |
| DA-103 | 15 | `hypothesis` entra no grupo de desenvolvimento. | Prevista na stack a partir da fase 15; só os testes a usam. |
| DA-104 | 15 | Quem tem dois papéis na mesma divisão recebe uma parte só, com os percentuais somados. | É um pagamento por pessoa, e os centavos são repartidos uma vez. |
| DA-105 | 15 | Nova ação `EDIT_FINANCE` (proprietário e administrador). `VIEW_FINANCE` vale também para o empresário com `can_view_finance`, que não vê comprovantes. | `VIEW_FINANCE` sozinha não separaria quem lê de quem lança. |
| DA-106 | 15 | O empresário com `can_view_finance` e sem `can_view_compositions` vê as receitas só no relatório; a aba exige as duas permissões. | Abrir a aba mostraria a composição, que o artista não liberou. |
| DA-107 | 15 | Mudar só as notas não refaz a divisão gravada; mudar qualquer valor a refaz com a divisão que vale agora para aquela data. | Corrigir uma nota não pode trocar os valores de ninguém. |
| DA-108 | 15 | Desfazer um pagamento apaga o comprovante. Para trocar o comprovante, desfaz-se e marca-se de novo. | Ele comprova um pagamento que deixou de existir. |
| DA-109 | 15 | No relatório, a receita conta no mês em que o período começa, e o total em reais soma as partes já arredondadas. | Um trimestre não é repartido entre meses; o total confere com o que os titulares recebem. |
| DA-110 | 15 | As receitas acompanham a composição: somem das telas quando ela vai para a lixeira e são apagadas com ela depois de 30 dias. | Mesma regra das métricas e dos direitos; ver o risco no relatório da fase 15. |
| DA-111 | 16 | O financeiro de um lançamento é só do proprietário do perfil artístico; o membro vê o lançamento, mas não o dinheiro. Novas ações `VIEW_FINANCE` e `EDIT_FINANCE` em lançamentos. | Confirma a leitura do D-055 pedida no plano. |
| DA-112 | 16 | O saldo pessoal conta só o que já foi pago, na data do pagamento; "a receber" fica à parte. Nos demais escopos, conta a receita líquida da música, pelo início do período. | É o critério de aceite: o saldo muda quando o pagamento é marcado. |
| DA-113 | 16 | As receitas de um lançamento, projeto ou artista incluem só músicas cujo financeiro a pessoa vê, com um aviso de quantas ficaram fora. Uma música em dois lançamentos conta nos dois, mas uma vez só no artista. | Ser dono do lançamento não dá acesso ao dinheiro de músicas de outros. |
| DA-114 | 16 | O escopo do artista soma os lançamentos dele e as músicas ligadas a ele, mesmo sem lançamento. | O plano pede o escopo, mas não o define. |
| DA-115 | 16 | Só despesas de projeto entram na atividade, sem valores e só para quem vê o financeiro dele. As de lançamento e as pessoais não entram, mesmo com música. | A atividade da música é lida por quem não pode saber desses gastos. |
| DA-116 | 16 | *(Alterada pela DA-156: as pessoais só com autorização.)* O empresário lê as despesas, inclusive as pessoais dos membros do artista (como pede o plano), mas não abre comprovantes. As pessoais dos membros aparecem só na lista, e não no saldo. | Mesma regra dos pagamentos (DA-105); ver o risco no relatório da fase 16. |
| DA-117 | 16 | Despesas são em reais, com data entre 01/01/2000 e hoje. | O modelo não tem moeda, e uma despesa futura é previsão: papel do orçamento. |
| DA-118 | 16 | Orçamento em branco é "sem previsão", diferente de zero: sem previsão não há variação nem alerta. | Sem previsto não há com o que comparar. |
| DA-119 | 16 | O saldo acumulado começa do zero no período escolhido. | O gráfico responde "como foi este período"; o saldo anterior aparece ao limpar as datas. |
| DA-120 | 16 | As despesas somem das telas com o lançamento ou projeto na lixeira e são apagadas com ele depois de 30 dias. | Mesma regra das receitas (DA-110). |
| DA-121 | 16 | A busca global não inclui despesas. | O título da tarefa 16.6 fala em busca, mas o texto pede só o menu e o atalho; a lista tem filtro por texto. |
| DA-122 | 17 | O aviso de convite diz quem convidou e se é projeto ou composição, sem título nem link: a pessoa responde pelo e-mail. Clicar nele abre a lista de notificações. | Mantém a DA-051: o cadastro não confirma o e-mail, e o link é a prova de que a pessoa o recebeu. O plano pedia "URL direta para o item". |
| DA-123 | 17 | Os avisos nunca trazem o texto dos comentários nem e-mails. | O comentário pode ser editado ou apagado, e o aviso não acompanharia. |
| DA-124 | 17 | Quem criou uma tarefa, é responsável por ela ou é autor de uma divisão só é avisado se ainda tiver acesso à composição. | Um aviso não pode contar o que a pessoa já não pode ver. |
| DA-125 | 17 | Abrir uma notificação é um GET que a marca como lida. | Continua sendo um link comum, que abre em outra aba e funciona pelo teclado; um pedido forjado só marcaria um aviso como lido. |
| DA-126 | 17 | `/aba/tarefas/?tarefa=<id>` abre a composição com a tarefa já na tela; notificações e calendário usam esse endereço. | A tarefa não tem página própria, só o modal. |
| DA-127 | 17 | Com a sessão expirada, o contador do sino responde 286 (o HTMX para de pedir) em vez de redirecionar. | O redirecionamento encaixaria a tela de login dentro do sino. |
| DA-128 | 17 | `purge_notifications` guarda o aviso de vencimento enquanto a tarefa estiver aberta. As não lidas nunca são apagadas. | Sem ele, o `check_deadlines` avisaria de novo, e o combinado é avisar uma vez só. |
| DA-129 | 17 | No calendário, os itens do dia seguem a urgência: vencidas, lançamentos, tarefas abertas e concluídas. "Todas as visíveis" inclui tarefas sem responsável. | O limite de 3 por dia não pode esconder o que está atrasado. |
| DA-130 | 17 | O Admin mostra só destinatário, tipo e datas das notificações. | O conteúdo é particular (`docs/permissoes.md` §1). |
| DA-131 | 18 | O responsável cadastra os links do artista em `/artistas/<id>/links/`. | O bloco "links do perfil" não teria conteúdo: até a fase 17, só lançamentos tinham essa tela. |
| DA-132 | 18 | Uma migration desliga os blocos dos perfis que já existiam. | Eles nasceram ligados antes de haver tela; publicar mostraria tudo sem a pessoa ter escolhido. |
| DA-133 | 18 | As páginas públicas não usam sessão, usuário nem token CSRF: saem iguais para todo visitante. | Elas vão para caches compartilhados (`Cache-Control: public`). |
| DA-134 | 18 | No Admin, a moderação é feita só pelas ações "Ocultar" e "Reexibir", por quem tem permissão de alterar perfis; os campos não são editáveis no formulário. | A edição direta permitiria ocultar sem motivo e sem avisar o responsável. |
| DA-135 | 18 | "Reexibir" libera o perfil, mas não o publica; o responsável é avisado e decide. | Publicar é escolha da pessoa. |
| DA-136 | 18 | O endereço antigo deixa de funcionar na hora, sem redirecionamento, e fica livre para outro perfil. | É o que o plano pede (avisar que o link muda); guardar endereços antigos exigiria outro modelo. |
| DA-137 | 18 | A discografia lista só os lançamentos do próprio perfil, sem as participações (feat.). | O disco é de outro artista, que pode não ter publicado nada. |
| DA-138 | 19 | No Admin, a equipe só ativa e desativa contas. Superusuários também mudam acessos (equipe, grupos, permissões). Ninguém cria contas por ali. | O plano lista só `User.is_active` como editável, mas alguém precisa poder dar acesso à equipe. Cadastrar exige aceitar os termos, o que só a pessoa pode fazer. |
| DA-139 | 19 | Contas antigas recebem a data do cadastro como aceite, com a versão dos termos vazia. | O plano pede a data; afirmar que aceitaram uma versão numerada seria falso. |
| DA-140 | 19 | A exportação inclui as composições criadas pela pessoa que ela ainda vê, ou que estão na lixeira dela. | Ter criado não dá acesso ao que outros fizeram depois que ela saiu. |
| DA-141 | 19 | Uma composição dentro de um projeto conta como compartilhada com os membros dele, mesmo sem papel direto. Quem a recebe ganha o papel direto. | Sem isso, a exclusão da conta apagaria uma música em que outras pessoas trabalham. |
| DA-142 | 19 | Em vez de transferir, a pessoa pode enviar o item compartilhado para a lixeira, um a um. | É a "saída explícita" do plano: o proprietário não pode simplesmente sair. Excluir já era direito dele. |
| DA-143 | 19 | O nome da pessoa continua nos créditos e nas divisões de direitos dos outros, sem e-mail nem vínculo com a conta. | É a autoria da obra. O restante (atividades, notificações, comentários) passa a "Usuário removido". |
| DA-144 | 19 | As notificações guardam quem as causou (`actor`). Na exclusão, só mudam textos ligados à conta por chave; se a pessoa trocou de nome, o texto dá lugar ao tipo do evento. | Buscar pelo nome atingiria homônimos. |
| DA-145 | 19 | Também saem com a conta: as importações de métricas (as métricas ficam), os contatos que nenhum registro cita e os e-mails dos demais. Tarefas abertas ficam sem responsável. | Só a pessoa via as importações e os contatos, e uma tarefa aberta precisa de alguém. |
| DA-146 | 19 | Uma divisão de direitos que esperava o aceite da pessoa volta a rascunho. | Ficaria parada para sempre; ativá-la sem aceite não seria correto. |
| DA-147 | 19 | Um superusuário só restaura da lixeira composições que ainda têm proprietário. | Sem dono, ninguém poderia cuidar dela. |
| DA-148 | 20 | `seed_demo --reset` apaga e recria; `--clear` só apaga. Sem opção, não faz nada se os dados já existem. | O plano pedia que `--reset` limpasse; quase sempre quem limpa quer recomeçar, e a outra opção cobre quem só quer remover. |
| DA-149 | 20 | Os dados de demonstração são das contas `@demo.compasso.test`. Se uma conta de verdade depender deles, a limpeza para sem apagar nada. | Permite usar o comando num banco que já tem dados. |
| DA-150 | 20 | JIT do PostgreSQL desligado na conexão. | Compilar custava até 80 ms em consultas de 4 ms (`docs/desempenho.md`). |
| DA-151 | 20 | CSP em todas as respostas: scripts só do próprio site; estilos embutidos permitidos. Substitui a parte da DA-009 sobre o script embutido do tema. | Barra script injetado; o Chart.js precisa do atributo `style`. |
| DA-152 | 20 | Uma janela de confirmação só (`confirm.js`), para `data-confirm` e `hx-confirm`. | Mesma aparência e mesmo comportamento em toda ação que apaga ou tira algo. |
| DA-153 | 20 | O Playwright não entra nas dependências; `scripts/screenshots.py` e o roteiro final o usam num ambiente à parte. | Só serve para capturas e conferência; o projeto roda sem ele. |
| DA-154 | 20 | Botões preenchidos usam um violeta um pouco mais escuro (`#7452F5`) que o da marca (`#7C5CFF`); as bordas dos campos ficaram mais escuras. | Com a cor da marca, o texto branco não chega ao contraste AA (4,5:1). |
| DA-155 | 20 | "Composição" é o termo dos títulos, botões e menus; "música" continua no texto corrido e em "Músicas em andamento" (D-034). | Um termo só para a entidade, sem deixar o texto artificial. |
| DA-156 | ajuste | Por decisão da pessoa, o empresário só vê as despesas pessoais de quem autorizar. A autorização é de cada membro (inclusive o responsável), para cada empresário, começa desligada e acaba quando a pessoa quiser, sair do artista ou o vínculo for revogado. Vínculos já existentes também começam sem autorização. | Despesa pessoal é dado da pessoa, e o responsável pelo artista não decide por ela. |
