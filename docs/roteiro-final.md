# Roteiro final

Conferência de cada funcionalidade, na ordem das fases. Executado pelo agente em 26/12/2026 (fases 14, 15, 16 e 18) e em 02/01/2027 (as demais), num Chrome real controlado por script, com bancos temporários. Não houve mudança no código do sistema entre as duas datas.

Para repetir à mão: `seed_demo --reset`, entre como Ana e siga a tabela. As contas e a senha estão no [`README`](../README.md#dados-de-demonstração).

## Fases 00 a 11

| Fase | Passo | Esperado | Resultado |
|---|---|---|---|
| 00 | Abrir `/saude/` e a página inicial sem login | Sistema e banco "ok"; convite para criar conta | ok |
| 01 | Escolher o tema escuro e recarregar | O tema continua escuro | ok |
| 01 | Abrir uma composição que não existe | Página de erro 404 | ok |
| 02 | Criar conta aceitando os termos | Vai para o primeiro acesso | ok |
| 02 | Entrar com a senha errada | Recusado, com a mesma mensagem para qualquer erro | ok |
| 02 | Abrir `/composicoes/` sem login e entrar | Volta para a tela pedida | ok |
| 03 | Completar o assistente do primeiro acesso | Chega ao painel | ok |
| 03 | Editar a bio em `/perfil/` | Mudança salva | ok |
| 03 | Criar um perfil artístico e um participante | Os dois aparecem nas listas | ok |
| 04 | Criar uma composição | Abre o detalhe | ok |
| 04 | Adicionar seções à letra e escrever | O texto aparece na letra completa | ok |
| 04 | Arrastar uma seção para outra posição | A ordem continua depois de recarregar | ok |
| 04 | Remover uma seção | Pede confirmação e remove | ok |
| 04 | Buscar `contramao`, sem acento | Encontra "Contramão" | ok |
| 04 | Filtrar a lista de composições | Só o que combina | ok |
| 04 | Excluir uma composição e restaurá-la em `/lixeira/` | Some (404) e volta | ok |
| 05 | Enviar um WAV e abrir o player | Toca; outra conta recebe 404 e visitante vai ao login | ok |
| 05 | Enviar um texto com nome `.mp3` | Recusado: conteúdo não corresponde à extensão | ok |
| 06 | Comparar as versões 1 e 2 de "Farol" | Mostra o BPM de 110 para 112 | ok |
| 06 | Salvar uma versão e restaurar a 1 | O BPM volta a 110 | ok |
| 07 | Criar um projeto e incluir uma composição | Aparece no projeto | ok |
| 07 | Convidar o Bruno como leitor; ele aceita | Antes 404; depois lê, mas editar dá 403 | ok |
| 07 | Remover o Bruno | Volta a receber 404 | ok |
| 07 | Entrar como Carla, a empresária | Lê o que a Ana liberou, não edita, não vê a banda | ok |
| 08 | Comentar numa composição | Aparece nos comentários e na atividade | ok |
| 09 | Mudar a etapa pela barra | Registrada na aba Fluxo | ok |
| 09 | Criar uma tarefa e concluir pela lista | Status salvo | ok |
| 09 | Arrastar o cartão no Kanban | Muda para "Em andamento" | ok |
| 10 | Criar um lançamento, pôr uma faixa e agendar | Fica "Agendado" | ok |
| 11 | Registrar streams na grade de métricas | O valor aparece no histórico | ok |

## Fases 12 a 20

| Fase | Passo | Esperado | Resultado |
|---|---|---|---|
| 12 | Baixar o modelo e importar uma planilha | Prévia com novas, substituídas e erros; depois, resumo | ok (23 verificações) |
| 12 | Importar de novo com outros valores e desfazer | Substitui e depois volta ao valor anterior | ok |
| 12 | Enviar outra planilha e indicar as colunas | Importada | ok |
| 13 | Abrir o painel, filtrar e trocar o tema | Cinco gráficos; filtro na URL; cores do tema | ok (23 verificações) |
| 14 | Criar uma divisão de direitos e pedir aceite | Só vale quando soma 100% e todos aceitam | ok (24 verificações) |
| 15 | Lançar uma receita e marcar um pagamento | Partes somam o líquido, até o centavo | ok (25 verificações) |
| 16 | Registrar despesa e orçamento; ver o resultado | Saldo, previsto e realizado corretos | ok (26 verificações) |
| 17 | Receber avisos, abrir o sino e o calendário | Contador, menu, dia e mês corretos | ok (24 verificações) |
| 18 | Publicar a página do artista e abrir sem login | Só os blocos liberados aparecem | ok (21 verificações) |
| 19 | Usar o Admin, exportar os dados e excluir uma conta | Moderação, ZIP e conta anônima | ok (23 verificações) |
| 20 | Cancelar o diálogo de confirmação com Esc | Nada é apagado | ok |
| 20 | `seed_demo` duas vezes e com `--reset` | Não duplica; recria | ok |
| 20 | Clone novo, seguindo só o README | Banco do zero, migrações, dados e sistema no ar | ok |
| 20 | 73 páginas nos temas claro e escuro | Sem falha de contraste, campo sem rótulo ou rolagem lateral | ok |

Em nenhuma tela houve erro 500, erro de JavaScript ou bloqueio da política de segurança.

## Observações

- Numa primeira rodada, alguns passos falharam nas fases 03, 04, 07, 12, 13 e 19. Todos os casos eram do script de conferência (texto antigo, espera curta ou seletor errado), e não do sistema. Com o script ajustado, todos passaram.
- O envio real de e-mail não foi testado: em desenvolvimento, as mensagens saem no terminal.
