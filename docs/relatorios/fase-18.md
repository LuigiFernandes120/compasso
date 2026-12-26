# Relatório da fase 18 — Perfis públicos

- **Data:** 26/12/2026
- **Branch:** `fase/18-perfis-publicos`, criada a partir da `main` em `ad23b6f` (fase 17 integrada a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 18 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Página pública** em `/a/<slug>/`, sem login: foto, nome, biografia, gêneros, discografia (só o que já foi lançado) e links. Tem tema claro e escuro, Open Graph e cabe na tela do celular.
- **Configuração** em `/artistas/<id>/publico/`, só para o responsável: publicar, escolher os blocos, trocar o endereço, ver a prévia e copiar o link. Tudo começa desligado.
- **Links do artista** em `/artistas/<id>/links/`, com o mesmo formulário dos lançamentos.
- **Imagens públicas** em `/midia/publico/`, entregues só se o perfil estiver público, o bloco ligado e, nas capas, o disco lançado.
- **Moderação** no Admin: "Ocultar" exige um motivo, tira a página do ar e avisa o responsável; "Reexibir" libera o perfil.
- **Lista** em `/artistas-publicos/`, com busca pelo nome, e `X-Robots-Tag: noindex` em todo o resto do site.

## Decisões do agente

- **DA-131:** criada a tela de links do artista, que o plano pressupunha e não existia.
- **DA-132:** uma migration desliga os blocos dos perfis que já existiam.
- **DA-133:** as páginas públicas não usam sessão nem usuário.
- **DA-134:** a moderação é feita só pelas ações do Admin, e não editando os campos.
- **DA-135:** "Reexibir" não publica; quem decide é o responsável.
- **DA-136:** o endereço antigo deixa de funcionar na hora, sem redirecionamento.
- **DA-137:** a discografia não lista participações em discos de outros artistas.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 383 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 2250 passed; Total coverage: 99%
```

O pytest rodou em quatro partes paralelas, com a cobertura somada; o total confere com os 2250 testes coletados. Nenhum teste de fase anterior precisou mudar.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver` e um banco separado (já removido). Foram 21 verificações, todas ok na última execução.

| Passo | Resultado |
|---|---|
| Configurar o perfil e ver a prévia, ainda privado | ok: a prévia abre; para o visitante, 404 |
| Publicar e abrir numa janela anônima | ok: nenhum cookie, nenhum e-mail na página |
| Link com `javascript:` | ok: recusado |
| Disco planejado ou agendado | ok: fora da página, e a capa responde 404 |
| Marcar o disco como lançado | ok: aparece em primeiro na discografia |
| Desligar o bloco da foto | ok: some da página, e a imagem responde 404 |
| Ocultar pelo Admin | ok: 404 para o visitante; o responsável recebe o aviso com o motivo e não consegue publicar |
| Tela de celular no tema escuro | ok: sem rolagem lateral |

As telas mostraram três defeitos, já corrigidos: o ano dos discos saía como "2.024", os interruptores usavam o azul do Bootstrap, e os links tinham pouco contraste no tema escuro.

O roteiro da fase 17 foi repetido, sem falhas.

## Pendências, riscos e backlog

- **Cache de 5 minutos**, pedido no plano: quem já abriu a página pode continuar vendo por até 5 minutos um bloco desligado ou um perfil despublicado. Para novos visitantes, a mudança vale na hora.
- Trocar o endereço quebra os links já divulgados, e outro perfil pode ficar com o antigo. A tela avisa.
- O violeta das caixas e interruptores marcados vale para o site todo, e não só para a tela nova.
- Há migrations novas em `profiles` e `notifications`: rode `python manage.py migrate` antes de revisar.
