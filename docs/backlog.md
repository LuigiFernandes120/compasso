# Backlog

## Próximos passos possíveis

O que ampliaria o produto, fora do escopo desta entrega.

| Tema | O que seria |
|---|---|
| Áudio | Forma de onda no player e comentários com marca de tempo no áudio |
| Composição | Cifras junto da letra |
| Métricas | Cidades e países dos ouvintes |
| Integrações | Ligar as APIs reais das plataformas; a interface está pronta (`docs/integracoes.md`) |
| Avisos | Notificações também por e-mail |
| Conta | Segundo fator de autenticação (2FA) |
| Arquitetura | API REST com frontend separado e, depois, aplicativo móvel |
| Operação | Deploy, com armazenamento de arquivos e cache compartilhados |

## Ideias das fases

Ideias que surgiram durante as fases e ficaram fora do escopo. Cada item diz de onde veio.

| Origem | Ideia |
|---|---|
| Fase 01 | Trocar o `{% query_string %}` próprio pelo `{% querystring %}` nativo do Django 5.2 (mesmo comportamento), se a pessoa preferir menos código próprio. |
| Fase 03 | Recortar a foto (quadrado) no navegador antes de enviar; hoje a imagem é só reduzida e o recorte é feito pelo CSS (`object-fit: cover`). |
| Fase 04 | Reordenar as seções da letra também pelo teclado (hoje só arrastando). |
| Fase 04 | Lista de perfis artísticos com busca, para a busca global oferecer "Ver todos" nesse grupo. |
| Fase 05 | Forma de onda no player (D-024). |
| Fase 05 | Num navegador em inglês, números e tamanhos saem no formato inglês ("1.7 MB"), porque o `LocaleMiddleware` segue o idioma do navegador. Como a interface é só pt-BR, bastaria retirá-lo. |
| Fase 07 | Confirmar o e-mail no cadastro; permitiria listar no sistema os convites recebidos (DA-051). |
| Fase 07 | Creditar de novo um participante já presente na composição, mesmo cadastrado por outra pessoa, sem expor o e-mail (DA-053). |
| Fase 07 | Mostrar no painel de compartilhamento os empresários que têm leitura pelo vínculo com o artista. |
| Fase 08 | Clicar num evento da aba Atividade e ir ao que mudou (versão, arquivo, comentário); os ids já ficam em `ActivityLog.data`. |
| Fase 09 | Esconder do Kanban as tarefas concluídas há muito tempo, se a coluna ficar longa (DA-066). |
| Fase 09 | Mover cartões do Kanban pelo teclado; hoje o caminho sem mouse é o campo de status da visão em lista. |
| Fase 10 | Escolher como participante (feat.) o perfil de outra pessoa, por busca entre os perfis públicos da fase 18 (DA-068). |
| Fase 10 | Cadastrar links de plataformas também para composições; o modelo já aceita, mas só artistas (fase 18) e lançamentos têm tela. |
| Fase 10 | Reordenar a tracklist pelo teclado (hoje só arrastando). |
| Fase 10 | Capa em resolução original para download; hoje é reduzida para 512 px, como as demais imagens. |
| Fase 11 | Mostrar as métricas do artista na área do empresário (`/gerenciados/`), para quem tem `can_view_metrics` (DA-077). |
| Fase 11 | Escolher a plataforma padrão da grade (hoje é a primeira da lista) e lembrar a última usada. |
| Fase 11 | Indicar visualmente que há mais abas à direita quando a barra da composição rola. |
| Fase 12 | Valor fixo no mapeamento (ex.: "todas as linhas são do Spotify"), para planilhas sem coluna de plataforma, tipo ou métrica. |
| Fase 12 | Ler os formatos nativos de cada plataforma, sem mapear colunas. |
| Fase 12 | Mostrar o id da música na tela, para preencher `id_alvo`; hoje ele aparece na mensagem de título ambíguo e no endereço da página. |
| Fase 13 | Cor fixa por música nos gráficos; hoje ela depende da posição entre as que aparecem e pode mudar com os filtros. |
| Fase 13 | Escolher de que artista é o cartão de crescimento sem filtrar o painel inteiro (DA-090). |
| Fase 14 | Pedir um motivo opcional ao recusar uma participação. |
| Fase 14 | Agrupar as abas da composição: com 12 (fase 15), as últimas ficam fora da vista em 1366 px e a barra rola. |
| Fase 15 | Impedir ou avisar a exclusão de uma composição com receitas pagas, que apaga o histórico de pagamentos. |
| Fase 15 | Registrar lançamentos e pagamentos na atividade, só para quem vê o financeiro. |
| Fase 16 | Pedir a cada membro que autorize o empresário a ver as despesas pessoais dele; hoje basta a permissão dada pelo proprietário do artista (DA-116). |
| Fase 16 | Avisar, ao excluir um lançamento ou projeto, que as despesas saem junto (DA-120). |
| Fase 16 | Orçamento também para projetos; hoje só lançamentos têm. |
| Fase 16 | Despesas em dólar, com cotação, como nas receitas. |
| Fase 17 | Confirmar o e-mail no cadastro; com isso, o aviso de convite poderia levar direto a ele (DA-122). |
| Fase 17 | Juntar avisos iguais e seguidos (lançar um disco avisa uma mudança de etapa por faixa). |
| Fase 17 | Avisar quando o papel de alguém muda ou o acesso é removido. |
| Fase 18 | Redirecionar o endereço público antigo depois de uma troca (DA-136). |
| Fase 18 | Mostrar na página pública os discos em que o artista participa, quando o perfil principal também for público (DA-137). |
| Fase 19 | Pedir um novo aceite quando `TERMS_VERSION` mudar; hoje a versão só é gravada no cadastro. |
| Fase 19 | Avisar por e-mail que a conta foi excluída, para o caso de não ter sido a própria pessoa. |
| Fase 20 | Paginar o Kanban; com milhares de tarefas ele fica lento (`docs/desempenho.md`). |
| Fase 20 | Tabela de totais por mês para o painel, se o volume de métricas crescer muito. |

## Implementadas

| Origem | Ideia | Onde |
|---|---|---|
| Fase 02 | Limitar os pedidos de "esqueci a senha" por IP | fase 02, ajuste pós-revisão (DA-021) |
| Fase 02 | Trocar o e-mail da conta com confirmação no endereço novo | fase 02, ajuste pós-revisão (DA-022) |
| Fase 03 | Notificar o empresário quando receber um convite de vínculo | fase 17 |
| Fase 01 | Content-Security-Policy sem scripts embutidos | fase 20 (DA-151) |
