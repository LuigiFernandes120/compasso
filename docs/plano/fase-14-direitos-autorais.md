# Fase 14 — Direitos autorais (divisão de participação)

**Branch:** `fase/14-direitos` · **Depende de:** fase 13 · **Tamanho:** L

## Objetivo
Registrar quem detém quanto de cada composição, em duas divisões independentes — **autoral** (letra/melodia) e **fonograma** (gravação) — com papel, aceite dos envolvidos, histórico e vigência por data.

## Leia antes
`docs/decisoes.md` (D-050, D-051, D-018), `docs/modelo-de-dados.md` (`rights`: `RightsSplit`, `RightsShare`), `docs/permissoes.md` §3 e §5.

## Tarefas

- [ ] **14.1 Modelos e migrations**: `RightsSplit` e `RightsShare` (apps/rights). Restrições:
  - `RightsShare.percentage` entre 0,01 e 100,00 com 2 casas (`DecimalField(5,2)`, validadores).
  - Único (split, participante, papel).
  - `UniqueConstraint` parcial: no máximo uma divisão `pending_acceptance|active` por (composição, tipo, `effective_from`).
- [ ] **14.2 Serviços** (`rights/services.py`):
  - `create_draft(composition, kind, effective_from, shares, user)` e `update_draft` (somente em `draft`).
  - `submit_split(split, user)`: valida **soma exatamente 100,00** usando `Decimal` (sem tolerância), nenhum percentual inválido, ao menos 1 participante. Para cada `RightsShare`: participante com **usuário vinculado** → `acceptance=pending`; sem conta → `not_applicable`. Se não houver `pending` → vai direto para `active`; senão → `pending_acceptance`.
  - `respond_share(share, user, accept: bool)`: apenas o usuário vinculado ao participante. **Qualquer recusa** devolve o split para `draft` (mantendo as respostas já dadas visíveis como histórico em `RightsShare`/log) e exige novo envio. Quando o último pendente aceita → `active`.
  - Ao ativar um split, outro `active` do **mesmo tipo e mesma** `effective_from` passa para `superseded`; splits com `effective_from` diferente permanecem `active` (valem em períodos diferentes).
  - `split_for(composition, kind, on_date)` → o `active` com maior `effective_from` ≤ `on_date` (ou `None`).
  - Splits `active|pending_acceptance|superseded` são **imutáveis**; mudar a divisão = criar novo split (histórico preservado).
  - Toda operação registra `log_activity`.
- [ ] **14.3 Permissões** (`docs/permissoes.md`): ver divisão = `VIEW_RIGHTS` (editor+); criar/editar/enviar = `EDIT_RIGHTS` (admin+); participante vinculado vê **a própria participação** e responde a ela mesmo sem papel na composição (página `Meus direitos`).
- [ ] **14.4 Aba “Direitos”** da composição (registrar no registro de abas): dois cartões — **Autoral** e **Fonograma** — mostrando a divisão **vigente hoje** (tabela: participante, papel, %, aceite), selo de status, e abaixo **linha do tempo** com todo o histórico (quem criou, quando, vigência, status, respostas).
  - Botão “Nova divisão” abre formulário com linhas dinâmicas (HTMX para adicionar/remover): participante (busca/criação rápida da fase 03), papel, percentual; **soma em tempo real** (JS pequeno) com indicador “faltam/sobram X%”; `effective_from`.
  - Sugestão de papéis conforme o tipo: autoral → letrista, melodista, arranjador; fonograma → intérprete, produtor, selo, outro.
  - Ações: salvar rascunho, enviar para aceite, excluir rascunho.
- [ ] **14.5 “Meus direitos”** `/direitos/`: lista das participações do usuário (composição, tipo, %, vigência, status) com **aceitar/recusar** nas pendentes. Item “Direitos” no menu.
- [ ] **14.6 Participantes**: ao enviar a divisão, se o participante não tem usuário vinculado e tem e-mail, mostrar a sugestão “convidar para a plataforma” (usa o fluxo de convite da fase 07 apenas se o participante também for colaborar; **não** enviar e-mail automático nesta fase).
- [ ] **14.7 Admin**: leitura apenas.

## Critérios de aceite
- Criar divisão autoral 50/30/20 e fonograma 60/40; enviar; participantes com conta aceitam em “Meus direitos”; sem conta ficam `not_applicable`; a divisão fica `active`.
- Soma 99,99 ou 100,01 é recusada com mensagem clara.
- Alterar a divisão cria um novo registro com nova vigência e o anterior continua no histórico; `split_for` respeita a data.
- Recusa de um participante devolve para rascunho.

## Testes obrigatórios
- Soma com `Decimal`: 33,33 + 33,33 + 33,34 = 100 (válido); 33,33 × 3 (inválido); 0,01 de limite; percentual 0 e >100.
- Máquina de estados completa (draft → pending_acceptance → active; recusa → draft; superseded).
- `split_for` com várias vigências (antes da primeira, entre, depois) e ausência.
- Imutabilidade (tentar editar `active` falha).
- Unicidade parcial por `effective_from`.
- Permissões (admin cria, editor só vê, commenter/viewer 403/404, participante vê só o seu).
- Concorrência simples: dois aceites simultâneos ativam uma única vez (`select_for_update`).

## Verificação
Definição de pronto.

## Roteiro de teste manual
Com duas contas e um participante sem conta, montar as duas divisões, aceitar/recusar, depois criar nova divisão com vigência futura.

## Fora de escopo
Cálculo de receita (fase 15), contratos ou assinatura digital, identificação fiscal (CPF).

## Ao terminar
Relatório `docs/relatorios/fase-14.md`, commit e **parar para revisão**.
