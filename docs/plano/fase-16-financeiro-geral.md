# Fase 16 — Controle financeiro geral

**Branch:** `fase/16-financeiro` · **Depende de:** fase 15 · **Tamanho:** L

## Objetivo
Controlar despesas (pessoais, por lançamento e por projeto), orçamento previsto × realizado por lançamento e relatórios de saldo, categorias, períodos e retorno por lançamento.

## Leia antes
`docs/decisoes.md` (D-055), `docs/modelo-de-dados.md` (`finance`), `docs/permissoes.md` §5.

## Tarefas

- [ ] **16.1 Modelos e migrations**: `Expense` (🗑) e `Budget`. `ExpenseCategory` como `TextChoices` fixo (`studio, producer, marketing, video, equipment, other`). `CheckConstraint`: `scope=personal` ⇒ sem `release`/`project`; `scope=release` ⇒ `release` preenchido; `scope=project` ⇒ `project` preenchido; `amount > 0`; `Budget` único por (release, category) com `planned_amount ≥ 0`.
- [ ] **16.2 Permissões** (`finance/permissions.py`, integradas à API de permissões):
  - Despesa **pessoal**: só o próprio usuário (e gerente vinculado com `can_view_finance`, leitura, quando o usuário é membro de perfil artístico por ele gerenciado).
  - Escopo **lançamento**: somente o `owner` do perfil artístico do lançamento vê, cria, edita e exclui. O `member` do perfil **não** vê o financeiro (D-055: só owner/admin). Registrar `DA-xxx` confirmando essa interpretação.
  - Escopo **projeto**: `owner` e `admin` do projeto.
  - Gerente com `can_view_finance`: leitura nos escopos dos artistas que gerencia.
- [ ] **16.3 Serviços**: `add_expense`, `update_expense`, `trash_expense`, `restore_expense`, `set_budget(release, category, planned_amount)`. Comprovante opcional validado (PDF/PNG/JPG, 10 MB) e servido por view autenticada. Registrar `Expense` na lixeira e `log_activity` quando houver `project`/composição.
- [ ] **16.4 Selectors/relatórios** (`finance/reports.py`, funções puras sobre querysets já filtrados por permissão; valores em `Decimal`):
  - `balance(scope_filter, period)` = **receitas − despesas**.
    - Receitas pessoais = soma de `RevenueDistribution.amount_brl` dos participantes vinculados ao usuário (separando `paga` e `a receber`).
    - Receitas de lançamento/projeto = soma de `RevenueEntry` líquida em BRL das composições do lançamento/projeto (para quem tem `VIEW_FINANCE`).
  - `expenses_by_category`, `expenses_by_month`, `release_roi(release)` = (receita líquida BRL − despesas) ÷ despesas, **`None`** quando despesas = 0.
  - `budget_vs_actual(release)` por categoria: previsto, realizado, variação (R$ e %), `over_budget` boolean.
- [ ] **16.5 Telas** `/financeiro/`:
  - **Visão geral** com seletor de escopo (Pessoal | Perfil artístico | Lançamento | Projeto), período e cartões (receitas, despesas, saldo, a receber); gráficos Chart.js (despesas por categoria — rosca; por mês — barras; saldo acumulado — linha) reaproveitando `static/js/charts.js`.
  - **Despesas**: lista filtrável (categoria, escopo, período, texto), CRUD em modal, comprovante.
  - **Orçamento do lançamento** (aba no detalhe do lançamento): tabela previsto × realizado com barras de progresso e alerta “acima do orçamento”; edição do previsto por categoria.
  - **Relatório de retorno** por lançamento (receita, despesa, ROI) na aba financeira do lançamento.
  - Exportar CSV das despesas e dos relatórios (injeção de fórmula tratada).
- [ ] **16.6 Registro na busca/menu**: item “Financeiro” no menu; atalho “Adicionar despesa” no topo da tela.

## Critérios de aceite
- Registrar despesas em 3 categorias de um lançamento com orçamento; o relatório mostra variação correta e alerta quando excede.
- Saldo pessoal = recebimentos do usuário − despesas pessoais; muda ao marcar distribuições como pagas.
- ROI aparece como “—” quando não há despesas.
- Quem não é owner (nem admin do projeto) não vê financeiro do lançamento/projeto; despesas pessoais de outra pessoa nunca aparecem.

## Testes obrigatórios
- Constraints de escopo no banco e em `clean()`.
- Relatórios com valores exatos (centavos): saldo, por categoria, por mês, ROI (incluindo zero), orçamento (igual, acima, abaixo, sem previsto).
- Permissões por escopo (owner, member, admin de projeto, gerente com/sem flag, estranho).
- Soft delete/restauração e efeito nos relatórios (excluídas não contam).
- Uploads de comprovante (válido, tipo falso, tamanho).
- Número fixo de queries nos relatórios.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Cadastrar 6 despesas variadas, definir orçamento, conferir os três gráficos, marcar um recebimento como pago e ver o saldo pessoal mudar.

## Fora de escopo
Múltiplas contas bancárias, conciliação, impostos, relatórios em PDF.

## Ao terminar
Relatório `docs/relatorios/fase-16.md`, commit e **parar para revisão**.
