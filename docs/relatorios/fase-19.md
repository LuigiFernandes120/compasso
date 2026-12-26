# Relatório da fase 19 — Administração da plataforma e LGPD

- **Data:** 26/12/2026
- **Branch:** `fase/19-admin-lgpd`, criada a partir da `main` em `3d583be` (fase 18 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 19 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Admin personalizado:** identidade do Compasso (claro e escuro), painel com oito números da plataforma e conteúdo dos usuários só para leitura. A equipe desativa e reativa contas e envia o link de nova senha; superusuários também veem o log e restauram composições da lixeira.
- **Termos e privacidade** em `/termos/` e `/privacidade/`, com o aviso de modelo acadêmico e links no rodapé e no cadastro.
- **Aceite obrigatório** no cadastro, com data e versão. Contas antigas recebem a data do cadastro.
- **Exportar meus dados** em `/conta/exportar/`: pede a senha e gera um ZIP com dez arquivos JSON e, se a pessoa quiser, os arquivos dela (até 500 MB).
- **Excluir minha conta** em `/conta/excluir/`: primeiro resolve o que é dividido com outras pessoas, depois pede a senha e a palavra `EXCLUIR`. A conta é anonimizada, e o e-mail fica livre.
- **`docs/lgpd.md`**, com o que é guardado, exportado, apagado e preservado, e as limitações.

## Decisões do agente

- **DA-138:** no Admin, a equipe só ativa e desativa contas; superusuários também mudam acessos; ninguém cria contas por ali.
- **DA-139:** contas antigas ficam com a versão dos termos vazia.
- **DA-140:** a exportação só inclui composições que a pessoa criou e ainda vê, ou que estão na lixeira dela.
- **DA-141:** uma composição dentro de um projeto conta como compartilhada com os membros dele.
- **DA-142:** em vez de transferir, a pessoa pode enviar o item compartilhado para a lixeira.
- **DA-143:** o nome continua nos créditos e nas divisões de direitos, sem e-mail nem vínculo.
- **DA-144:** as notificações passam a guardar quem as causou, para trocar o nome certo na exclusão.
- **DA-145:** também saem as importações, os contatos que nenhum registro cita e os e-mails dos demais.
- **DA-146:** uma divisão de direitos que esperava o aceite da pessoa volta a rascunho.
- **DA-147:** só se restaura da lixeira, pelo Admin, uma composição que ainda tem proprietário.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 396 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 2331 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 2331 testes coletados.

**Testes de fases anteriores alterados:**

- Os cadastros de `test_signup.py`, `test_login.py`, `test_onboarding.py` e `projects/tests/test_views.py` agora marcam o aceite dos termos.
- `test_admin_add_user_by_email` foi removido: contas não são mais criadas pelo Admin (DA-138).

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Foram 24 verificações, todas ok na última execução.

| Passo | Resultado |
|---|---|
| Cadastro sem marcar o aceite | ok: recusado; marcando, a conta é criada |
| Painel do Admin | ok: oito cartões, nos temas claro e escuro |
| Abrir um usuário e uma composição no Admin | ok: sem campo de senha; a composição é só leitura |
| Desativar uma conta | ok: a pessoa não entra mais |
| Exportar com a senha errada | ok: recusado |
| Exportar e abrir o ZIP | ok: JSON válido, sem e-mails de outras pessoas |
| Excluir com três pendências | ok: bloqueado até transferir ou enviar cada uma para a lixeira |
| Excluir sem digitar `EXCLUIR` | ok: recusado |
| Depois da exclusão | ok: sessão encerrada e login recusado; os outros veem "Usuário removido" |

O roteiro da fase 18 foi repetido, sem falhas.

## Pendências, riscos e backlog

- **Preencher o contato** da política de privacidade; hoje é um espaço reservado.
- **A exclusão definitiva depende do `purge_trash` agendado.** Sem ele, os itens só da pessoa ficam na lixeira além dos 30 dias.
- **Notificações antigas** não registram quem as causou, então as que outros receberam mantêm o nome de quem sair.
- As demais limitações estão em `docs/lgpd.md`.
- **Backlog:** novo aceite quando os termos mudarem e aviso por e-mail da exclusão.
- Há migrations novas em `accounts` e `notifications`: rode `python manage.py migrate` antes de revisar.
