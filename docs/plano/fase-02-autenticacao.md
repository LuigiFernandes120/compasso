# Fase 02 — Autenticação

**Branch:** `fase/02-autenticacao` · **Depende de:** fase 01 · **Tamanho:** M

## Objetivo
Cadastro, login por e-mail, logout, recuperação e troca de senha, com proteção básica contra tentativas em excesso. Todas as telas em pt-BR.

## Leia antes
`docs/decisoes.md` (D-016), `AGENTS.md` §4 (segurança).

## Tarefas

- [ ] **02.1 Formulários** em `apps/accounts/forms.py`:
  - `SignUpForm`: `email`, `full_name`, `password1`, `password2` (validação de senha do Django; mensagens traduzidas); e-mail normalizado em minúsculas e **único sem diferenciar caixa**.
  - `EmailAuthenticationForm`: campo `email` (rótulo “E-mail”), mensagens de erro genéricas (“E-mail ou senha incorretos”) sem revelar se a conta existe.
- [ ] **02.2 Views e URLs** (`/conta/...`, nomes em inglês, namespace `accounts`):
  - `signup/` (redireciona logado para `/`), `login/`, `logout/` (**somente POST**), `password-reset/` (+ `done`, `confirm/<uidb64>/<token>/`, `complete`), `password-change/` (+ `done`), `settings/` (editar `full_name`).
  - `next` seguro: usar `url_has_allowed_host_and_scheme`; ignorar valores externos.
- [ ] **02.3 Templates** em `templates/accounts/` usando `auth_base.html` e crispy: login, cadastro, reset (4 telas), troca de senha, configurações da conta. E-mail de reset em texto simples **e** HTML (`registration/password_reset_email.*`) em pt-BR com o nome “Compasso”.
- [ ] **02.4 Limitação de tentativas.** `accounts.throttle`: contador em cache (`LocMemCache`) por (e-mail normalizado + IP): **5 falhas em 15 minutos** bloqueiam novas tentativas por 15 minutos com mensagem clara; sucesso zera. Sem dependências externas. Registrar `DA-xxx` explicando que em produção o cache deveria ser compartilhado.
- [ ] **02.5 Sinal de último login** e campo `last_login` visível no Admin. Admin de `User` com busca por e-mail, filtros `is_active/is_staff`, ação “desativar selecionados”.
- [ ] **02.6 Barra do usuário** no layout: nome, e-mail, link para configurações e botão “Sair” (formulário POST).
- [ ] **02.7 Proteção de rotas.** Mixin/decorator `LoginRequiredMixin` padrão; configurar `LOGIN_URL`. Um teste varre as URLs protegidas existentes e confirma redirecionamento para login (lista mantida em `tests/test_protected_urls.py` e ampliada a cada fase).

## Critérios de aceite
- Fluxo completo: cadastrar → entrar → sair → “esqueci a senha” (e-mail aparece no console) → redefinir → entrar.
- E-mails duplicados com caixa diferente são rejeitados.
- Após 5 falhas seguidas, a 6ª tentativa é bloqueada mesmo com a senha correta, até o prazo expirar.
- `next=https://externo.com` é ignorado; `next=/composicoes/` é respeitado.
- `GET /conta/logout/` não faz logout (405).

## Testes obrigatórios
- Cadastro válido/inválido (senha fraca, e-mails duplicados com caixa diferente, senhas diferentes).
- Login válido/ inválido (mensagem genérica), usuário inativo.
- Throttle: contagem, bloqueio, expiração (use `time-machine` ou cache manipulado), reset após sucesso.
- Fluxo de reset com `mail.outbox`: link do e-mail funciona uma única vez; token inválido mostra erro.
- Troca de senha exige senha atual; sessão continua válida após a troca (`update_session_auth_hash`).
- Redirect aberto bloqueado.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Executar o fluxo completo no navegador, nos dois temas, e provocar o bloqueio por tentativas.

## Fora de escopo
Onboarding (fase 03), aceite de termos (fase 19), 2FA, login social.

## Ao terminar
Relatório `docs/relatorios/fase-02.md`, commit e **parar para revisão**.
