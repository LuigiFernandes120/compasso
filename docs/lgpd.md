# Dados pessoais e LGPD

Como o Compasso trata dados pessoais e o que acontece quando alguém exporta os dados ou exclui a conta. O texto para os usuários está em `/privacidade/` e `/termos/`.

## Dados, finalidade e prazo

| Dado | Para quê | Por quanto tempo |
|---|---|---|
| E-mail, nome, senha (hash), datas de cadastro e acesso | Entrar e identificar a pessoa para quem trabalha com ela | Enquanto a conta existir |
| Aceite dos termos (data e versão) | Comprovar o aceite | Fica no registro anônimo |
| Perfil: nome de exibição, biografia, funções, foto | Apresentar a pessoa aos colaboradores | Enquanto a conta existir |
| Composições, letras, versões, arquivos, lançamentos | O serviço em si | Até 30 dias depois de ir para a lixeira |
| Comentários, tarefas, atividades | Trabalho em conjunto e histórico | Enquanto o item existir |
| Métricas e planilhas importadas | Painel de desempenho | Enquanto o item ou a conta existir |
| Divisões, receitas, pagamentos, despesas e comprovantes | Controle financeiro | Enquanto o item ou a conta existir |
| Participantes: nome e e-mail opcional de outras pessoas | Créditos e direitos | Enquanto citados |
| Convites: e-mail convidado | Dar acesso | Enquanto o item existir |
| Notificações | Avisar | 90 dias depois de lidas |

Não são coletados CPF, documentos, dados bancários nem cookies de terceiros.

## Exportar meus dados (`/conta/exportar/`)

Pede a senha e gera um ZIP na hora. Nada fica guardado no servidor.

| Arquivo | Conteúdo |
|---|---|
| `conta.json` | Conta e perfil |
| `perfis_artisticos.json` | Perfis em que a pessoa é membro |
| `composicoes.json` | As que ela criou e ainda vê, e as da lixeira dela: dados, letra, versões, créditos, tags |
| `tarefas.json` | Atribuídas a ela |
| `comentarios.json` | Escritos por ela |
| `lancamentos.json` | Dos seus perfis artísticos |
| `metricas.json` | Dos perfis e composições acima |
| `direitos.json` | Suas participações e recebimentos |
| `despesas_pessoais.json` | Suas despesas pessoais, fora da lixeira |
| `notificacoes.json` | Recebidas |
| `arquivos/` | Só se pedido, até 500 MB: anexos, fotos, comprovantes pessoais e planilhas |

De outras pessoas, aparece só o nome (membros, créditos, autores de versões). E-mails, comentários e valores de terceiros ficam de fora. Um texto livre escrito pela própria pessoa, como as notas de uma composição, sai como está.

## Excluir minha conta (`/conta/excluir/`)

1. **Pendências:** cada composição, projeto ou perfil artístico que a pessoa possui e divide com outros precisa ser transferido ou enviado para a lixeira.
2. **Confirmação:** senha e a palavra `EXCLUIR`.
3. **Exclusão**, numa transação só (`apps/accounts/deletion.py`).

| O que acontece | Dados | Por quê |
|---|---|---|
| **Apagado na hora** | Foto, biografia, funções; fotos dos artistas que eram só dela; notificações recebidas; despesas pessoais; planilhas importadas; acessos e vínculos; convites pendentes; contatos que nenhum registro cita | Só interessam à pessoa |
| **Apagado em 30 dias** | Composições, projetos e perfis artísticos só dela | Segue a regra da lixeira; depende do `purge_trash` agendado |
| **Anonimizado** | O registro da conta: e-mail `removido-<id>@invalid.local`, nome "Usuário removido", sem senha e sem acesso. O nome dela em atividades e notificações dos outros | Comentários, versões e pagamentos dos outros apontam para esse registro |
| **Preservado** | Comentários, versões, arquivos e despesas em trabalhos de outras pessoas, sem o nome dela; o nome nos créditos e nas divisões, sem e-mail nem vínculo | Pertencem ao trabalho em conjunto; o crédito é a autoria da obra |

O e-mail original fica livre para um novo cadastro. A conta não pode ser recuperada.

## Limitações

- **Projeto acadêmico:** não há encarregado de dados (DPO), relatório de impacto nem revisão jurídica. O contato na política é um espaço a preencher.
- **Textos escritos por outros** não são alterados: um comentário que cite a pessoa pelo nome continua como está. O mesmo vale para um contato com o e-mail dela que nunca foi vinculado à conta.
- **Notificações anteriores à fase 19** não registram quem as causou, então as que outros receberam mantêm o nome.
- **Direitos em músicas de uma pessoa só:** se ela excluir a conta, os titulares perdem o histórico quando a música for apagada, como já ocorre ao enviá-la para a lixeira.
- **Cópias de segurança** do banco, se alguém as fizer, não são alteradas.
- **Quem administra a plataforma** lê o conteúdo pelo Admin, para suporte. As despesas pessoais e o texto das notificações não aparecem lá.
