# Fase 15 — Receitas, royalties e pagamentos

**Branch:** `fase/15-royalties` · **Depende de:** fase 14 · **Tamanho:** L

## Objetivo
Registrar receitas por faixa/plataforma/período (bruto, taxas e impostos), dividir o **líquido** entre os titulares usando a divisão vigente, e acompanhar o status de pagamento de cada parte.

## Leia antes
`docs/decisoes.md` (D-051 a D-054), `docs/modelo-de-dados.md` (`RevenueEntry`, `RevenueDistribution`), fase 14 (`split_for`).

## Tarefas

- [ ] **15.1 Modelos e migrations**: `RevenueEntry`, `RevenueDistribution`. `net` armazenado = `gross − distributor_fee − taxes` com `CheckConstraint net >= 0`; `exchange_rate` obrigatório e > 0 quando `currency = USD`, nulo quando `BRL`. `period_end ≥ period_start`.
- [ ] **15.2 Função de alocação** `rights/allocation.py::allocate(net: Decimal, shares: list[(id, Decimal pct)]) -> dict[id, Decimal]`, função **pura**:
  - Calcula a cota exata de cada um (`net × pct / 100`), trunca para centavos (`ROUND_DOWN`), e distribui os centavos restantes pelos **maiores restos** (empate: maior percentual; depois menor id) — método do maior resto.
  - Garante `sum(resultado) == net` **exatamente** e nenhum valor negativo.
  - Rejeita percentuais que não somem 100,00.
- [ ] **15.3 Serviços** (`rights/services.py`):
  - `register_revenue(composition, revenue_type, platform, period_start, period_end, gross, distributor_fee, taxes, currency, exchange_rate, notes, user)`: escolhe o tipo de divisão (`master` → `master`; `publishing` → `authorship`), obtém `split_for(composition, kind, period_start)`; **sem divisão ativa → erro** “Defina a divisão de direitos antes de lançar receita”; cria a entrada e as `RevenueDistribution` (cópia do percentual, valor na moeda do lançamento e `amount_brl = (amount × exchange_rate)` quantizado a 2 casas **por linha**; BRL → igual).
  - `update_revenue`: permitido **apenas se nenhuma distribuição foi paga**; recalcula (apaga e recria distribuições) em transação; se já houver pagamento, só `notes` pode mudar.
  - `delete_revenue`: só sem pagamentos.
  - `mark_paid(distribution, paid_at, receipt=None, user)` / `mark_unpaid`: `owner|admin` da composição. Comprovante validado (PDF/PNG/JPG, máx. 10 MB, mesma validação de assinatura da fase 05) e servido por view autenticada para `owner|admin` e para o próprio participante.
- [ ] **15.4 Permissões**: criar/editar/ver receitas da composição = `VIEW_FINANCE` (owner/admin); participante vinculado vê apenas **suas** distribuições. Gerente com `can_view_finance` vê em leitura as receitas das composições do artista.
- [ ] **15.5 Aba “Receitas”** na composição: tabela de lançamentos (período, plataforma, tipo, bruto, taxas, líquido, moeda) com expandir para ver a divisão por participante e status de pagamento; formulário de novo lançamento com cálculo ao vivo do líquido e **prévia da divisão** (mostra quanto cada um receberia antes de salvar); ações de pagamento por linha.
- [ ] **15.6 “Meus recebimentos”** `/recebimentos/` (menu “Direitos”): distribuições do usuário (via participantes vinculados), com totais **a receber** e **recebido** por moeda, filtros por período, composição e status; comprovante visível quando pago.
- [ ] **15.7 Relatórios de receita** `/direitos/receitas/` (para quem tem `VIEW_FINANCE`): receita **por música**, **por plataforma** e **por período** (mês), em tabela + gráfico simples (Chart.js), filtros por moeda/intervalo, e exportação CSV (segura contra injeção de fórmula). Valores em BRL convertidos pelas cotações informadas; USD também exibido separadamente.
- [ ] **15.8 Dependências de teste**: adicionar `hypothesis` ao grupo dev (registrar `DA-xxx`).

## Critérios de aceite
- R$ 1.000,00 brutos, taxa R$ 100,00, impostos R$ 50,00 → líquido R$ 850,00; dividido 50/30/20 → 425,00 / 255,00 / 170,00.
- Divisão com 3 partes iguais de R$ 100,00 → 33,34 / 33,33 / 33,33 (soma exata).
- USD com cotação 5,20 grava `amount_brl` por linha; sem cotação é recusado.
- Editar o valor depois de marcar um pagamento é recusado; marcar como não pago libera a edição.
- A divisão usada é a vigente na data de `period_start`, mesmo que a divisão tenha mudado depois.

## Testes obrigatórios
- **`allocate`**: casos fixos (3 partes iguais, 0,01 entre 3, percentuais com 2 casas, uma parte 0,01%, valor 0) **e** teste de propriedade com `hypothesis` (soma exata, não negativo, ordem estável, determinismo).
- `register_revenue`: tipo `master` × `publishing` escolhem a divisão certa; sem divisão → erro; vigência por data; USD/BRL; net negativo recusado.
- Edição/exclusão bloqueadas com pagamento; recalcular substitui as distribuições sem duplicar.
- Permissões: owner/admin, editor (404/403), participante só o seu, gerente com/sem flag.
- Comprovante: validação de arquivo, acesso por view autenticada.
- Relatórios com resultados exatos e conversão de moeda.

## Verificação
Definição de pronto.

## Roteiro de teste manual
Lançar receita de teste em duas plataformas, conferir a prévia, salvar, marcar um pagamento com comprovante, ver “Meus recebimentos” na conta do participante.

## Fora de escopo
Pagamentos reais, integração bancária, retenção de impostos por jurisdição, importação de relatórios de receita.

## Ao terminar
Relatório `docs/relatorios/fase-15.md`, commit e **parar para revisão**.
