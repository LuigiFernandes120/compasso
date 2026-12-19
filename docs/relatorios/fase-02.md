# Relatório da fase 02 — Autenticação

- **Data:** 19/12/2026
- **Branch:** `fase/02-autenticacao` (a partir da `main` em `9af3180`, com a fase 01 integrada)
- **Último commit:** o commit final da fase (`docs: add phase 02 report and agent decisions`); ver `git log -1`

## O que foi entregue

- **Cadastro** (`/conta/cadastro/`): e-mail, nome e senha duas vezes, com os validadores de senha do Django e as mensagens em pt-BR. O e-mail é gravado em minúsculas e não pode repetir, sem diferenciar maiúsculas. Depois do cadastro a pessoa já entra logada.
- **Login por e-mail** (`/conta/entrar/`), com mensagem genérica "E-mail ou senha incorretos." (inclusive para conta desativada) e `next` seguro. **Logout** só por POST (`GET /conta/sair/` → 405).
- **Limite de tentativas** (`apps/accounts/throttle.py`): 5 falhas em 15 minutos para o mesmo par e-mail + IP bloqueiam por 15 minutos, mesmo com a senha certa; um sucesso zera a contagem. Usa o cache local, sem dependências novas.
- **Senha:** "esqueci a senha" com as 4 telas e e-mail em pt-BR em texto e HTML (link de uso único, válido por 24 h). Troca de senha que exige a senha atual e mantém a sessão.
- **Configurações da conta** (`/conta/configuracoes/`): editar o nome; mostra o e-mail, a data de cadastro e o último acesso.
- **Admin:** `last_login` na lista, busca por e-mail, filtros `is_active`/`is_staff` e a ação "Desativar usuários selecionados".
- **Layout:** o menu do usuário mostra nome, e-mail, Configurações e Sair (POST). Os links "Entrar" e "Criar conta" da apresentação agora funcionam.
- **Rotas protegidas:** `tests/test_protected_urls.py` confere que cada tela restrita redireciona o visitante para o login com `next`. A lista deve crescer a cada fase.

## Decisões do agente

- **DA-016:** limite de tentativas no `LocMemCache` por e-mail + IP (`REMOTE_ADDR`), com janela fixa. Em produção seria preciso um cache compartilhado.
- **DA-017:** nome obrigatório no cadastro e nas configurações; login automático após o cadastro.
- **DA-018:** caminhos de conta em pt-BR (`/conta/entrar/`, `/conta/sair/`...), decidido pela pessoa na revisão.
- **DA-019:** o último login usa o receptor nativo do Django; a ação de desativar ignora a própria conta de quem a executa.
- **DA-020:** mensagem genérica também para conta inativa; links de redefinição valem 24 h.
- A DA-004 (login provisório pelo Admin) foi encerrada: `LOGIN_URL = "accounts:login"`.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 164 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 187 passed; Total coverage: 99.32%
$ pre-commit run --all-files                        → todos os hooks Passed
$ python manage.py check --deploy --settings=config.settings.prod
  → 1 aviso esperado: security.W021 (SECURE_HSTS_PRELOAD=False, de propósito)
```

As 3 linhas sem cobertura em `throttle.py` tratam uma condição de corrida rara: a chave do contador expirar entre o `add` e o `incr`.

## Resultado do roteiro manual

Executado pelo agente via `runserver` e `curl`, com um usuário temporário (apagado no fim).

| Passo | Resultado |
|---|---|
| Cadastrar | ok: 302 para `/`, mensagem "Conta criada com sucesso…" e "Olá, Roteiro" no painel |
| Cadastrar o mesmo e-mail com outra caixa | ok: "Já existe uma conta com este e-mail." |
| `GET /conta/logout/` (hoje `/conta/sair/`) | ok: 405, a sessão continua |
| Sair (POST) | ok: 302 para `/` |
| Entrar com `next=https://externo.com` | ok: ignorado, vai para `/` |
| Entrar com `next=/composicoes/` | ok: vai para `/composicoes/` |
| "Esqueci a senha" | ok: o e-mail aparece no console com o assunto "Compasso: redefinição de senha" e o link |
| Abrir o link e definir a senha nova | ok: vai para a tela de conclusão |
| Reabrir o mesmo link | ok: "Link inválido" |
| Entrar com a senha nova | ok |
| 5 senhas erradas e a 6ª tentativa com a senha **certa** | ok: bloqueada com "Muitas tentativas de login sem sucesso. Tente novamente em 15 minutos." |
| Fluxo nos dois temas, no navegador | **a pessoa confirma** (as telas usam `auth_base.html`, com o seletor de tema no topo do cartão) |

## Pendências, riscos e backlog

- O bloqueio fica na memória do processo: reiniciar o `runserver` o desfaz (anotado no README).
- O Admin continua com o próprio login em `/admin/login/` (sem limite de tentativas), o que é aceitável para uso local.
- As duas ideias enviadas ao backlog foram implementadas na revisão (ver abaixo).

## Ajustes pós-revisão

Pedidos pela pessoa ao revisar a fase:

- **Caminhos em pt-BR (DA-018):** `cadastro/`, `entrar/`, `sair/`, `senha/redefinir/...`, `senha/alterar/...`, `configuracoes/`. Um teste (`test_urls.py`) fixa cada caminho.
- **Limite de "esqueci a senha" (DA-021):** 5 pedidos por hora por IP. O `throttle.py` virou a classe `RateLimit`, com as instâncias `LOGIN` e `PASSWORD_RESET`.
- **Troca de e-mail com confirmação (DA-022):** `/conta/configuracoes/email/` pede o e-mail novo e a senha atual; o link vai para o endereço novo, a confirmação é feita por POST e o endereço antigo recebe um aviso.
- **Histórico:** o commit `ff26d7a` (limite de "esqueci a senha"), sozinho, deixa o formulário de login usando a API antiga do `throttle`; isso é corrigido no commit seguinte, `b61bf46`. O histórico não foi reescrito, por regra do projeto.
- **Definição de pronto depois dos ajustes:** ruff ok; format ok; `check` ok; `makemigrations --check` sem mudanças; **218 testes passando**, cobertura total de 99%.
- **Roteiro manual dos ajustes** (via `runserver` e `curl`, com usuário temporário apagado no fim): entrar em `/conta/entrar/` → ok; pedir a troca de e-mail → o link chega no console ("Compasso: confirme seu novo e-mail"); abrir o link → mostra "Confirmar troca" sem alterar nada; confirmar (POST) → "E-mail da conta alterado para …" e aviso ao endereço antigo; 6 pedidos de "esqueci a senha" do mesmo IP → os 5 primeiros passam e o 6º mostra "Muitos pedidos de redefinição de senha. Tente novamente em 60 minutos."
