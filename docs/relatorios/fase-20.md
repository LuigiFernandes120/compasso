# Relatório da fase 20 — Polimento, dados de demonstração e documentação

- **Data:** 02/01/2027 (iniciada em 26/12/2026)
- **Branch:** `fase/20-polimento-demo-docs`, criada a partir da `main` em `d6adacb`. A primeira parte (até `3d621ae`) já foi integrada à `main` a pedido da pessoa.
- **Último commit:** o commit final da fase (`docs: add phase 20 report and final checklist`), marcado com a tag local `v1.0.0`.

## O que foi entregue

- **`seed_demo`:** quatro contas e um cenário completo, da ideia da letra ao pagamento. Não duplica, recria com `--reset` e só apaga com `--clear`.
- **Interface:** caminho de navegação no topo das telas internas, uma só janela de confirmação para ações que apagam ou removem, logotipo, contraste AA nos dois temas, erros ligados aos campos.
- **Desempenho:** a atividade e a exclusão de conta ficaram bem mais rápidas com muitos dados, e há um máximo de consultas testado por tela (`docs/desempenho.md`).
- **Segurança:** política de conteúdo (CSP), varredura de acesso com todas as rotas do sistema e checklist em `docs/seguranca.md`.
- **Documentação:** README final, arquitetura, diagrama do banco gerado dos modelos, 15 capturas de tela, backlog consolidado e roteiro final.

**Defeitos encontrados e corrigidos:**

- Uma foto do tipo "bomba de descompressão" muito grande causava erro 500 no envio.
- A foto da conta ficava no disco depois de apagar o perfil de vez.
- As bordas dos campos tinham contraste 1,3:1; a caixa de seleção quase sumia no tema escuro.

## Decisões do agente

- **DA-148:** `--reset` recria; `--clear` só apaga.
- **DA-149:** a limpeza para sem apagar nada se uma conta de verdade depender da demonstração.
- **DA-150:** JIT do PostgreSQL desligado.
- **DA-151:** CSP sem scripts embutidos; estilos embutidos permitidos.
- **DA-152:** uma janela de confirmação única.
- **DA-153:** Playwright fora das dependências do projeto.
- **DA-154:** botões e bordas de campos mais escuros que a cor da marca, pelo contraste.
- **DA-155:** quando usar "composição" e quando usar "música".

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 419 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 2432 passed; Total coverage: 99%
$ python manage.py check --deploy (prod)            → 1 aviso, explicado em docs/seguranca.md
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 2432 testes coletados. Os módulos críticos ficaram entre 98% e 100%.

**Testes de fases anteriores alterados:**

- `test_layout_has_sidebar_theme_toggle_and_htmx_csrf` procura o arquivo do tema, que deixou de ser um script embutido.
- Os testes de `is_blocked`, `owner_membership` e `restore_artist` mudaram porque essas funções, sem uso no sistema, foram removidas.

## Resultado do roteiro manual

Executado pelo agente num Chrome real controlado por script, com bancos temporários já removidos. Todos os passos de [`docs/roteiro-final.md`](../roteiro-final.md) terminaram ok, inclusive a instalação num clone novo seguindo só o README (em Linux, com Docker). A auditoria de 73 páginas nos dois temas não encontrou falhas.

## O projeto em números

| | |
|---|---|
| Apps | 11 |
| Modelos | 35 |
| Migrações | 35 |
| Testes | 2432 |
| Cobertura | 99% |
| Código Python, sem testes nem migrações | cerca de 22.500 linhas |
| Testes | cerca de 17.500 linhas |
| Templates | 171 arquivos, 4.700 linhas |
| CSS e JavaScript próprios | 2.100 linhas |
| Decisões do agente | 155 |

## Pendências e riscos

- **Decisão da pessoa (DA-116):** hoje o empresário com permissão financeira vê as despesas pessoais de todos os membros do artista, como diz o plano. A alternativa é pedir a autorização de cada membro. *Resolvida depois da fase: só com autorização (DA-156).*
- **Pillow:** há uma falha conhecida sem versão corrigida, num módulo que o projeto não usa. Atualizar quando sair.
- **Kanban com milhares de tarefas** fica lento; está no backlog.
- **Windows:** os comandos do README para PowerShell não foram executados nesta fase.
- A revisão da pessoa, com leitor de tela e em outros navegadores, não foi feita: a conferência usou só o Chrome.
