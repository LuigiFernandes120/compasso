# Relatório da fase 03 — Perfis e onboarding

- **Data:** 19/12/2026
- **Branch:** `fase/03-perfis`, criada a partir de `fase/02-autenticacao` em `9368d32` (DA-023). A fase 02 ainda não foi integrada na `main`.
- **Último commit:** o commit final da fase (`docs: add phase 03 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **03.1 Modelos** (`apps/profiles`):
  - `Profile` (1:1 com a conta, criado por sinal e por migration de backfill), `Genre` (21 gêneros semeados por migration), `ArtistProfile` (com lixeira), `ArtistMember`, `ManagerLink` e `Participant`.
  - O banco garante: um único dono por perfil, uma única participação por pessoa e no máximo um vínculo aberto por artista e empresário.
  - Chaves para usuário usam `PROTECT`.
- **03.2 Onboarding** (`/bem-vindo/`):
  - Três passos: funções (pelo menos uma); perfil artístico (dá para pular); primeiros passos (atalhos "em breve" até as telas existirem).
  - O `OnboardingMiddleware` leva ao assistente quem ainda não terminou. Ficam liberados `/conta/`, `/admin/`, a rota de saúde, `/midia/` e os estáticos. Pedidos HTMX recebem `HX-Redirect`.
- **03.3 Perfil do usuário** (`/perfil/`): nome de exibição, bio, funções e foto. A foto aparece no menu do topo.
- **03.4 Perfis artísticos** (`/artistas/`):
  - Lista "meus perfis", criar, editar (só o dono) e um detalhe com abas (Resumo, mais as abas "em breve").
  - Lixeira pelo registro da fase 01; só o dono vê e restaura.
  - Membros: adicionar por e-mail de conta existente (senão orienta a criar conta), remover, sair do perfil e transferir a propriedade.
  - Foto com as mesmas validações do avatar.
- **03.5 Vínculo com empresário**:
  - Em `/artistas/<id>/vinculos/` o dono convida pelo e-mail, liga e desliga as três permissões e revoga.
  - Em `/vinculos/` o empresário aceita ou recusa e vê os artistas que gerencia.
  - Fica registrado quem convidou, quando respondeu, quem revogou e quando.
- **03.6 Participantes** (`/participantes/`):
  - Cadastro, edição, exclusão e busca sem acento.
  - Sugestão de vínculo com a conta de mesmo e-mail, confirmada por quem criou o participante.
  - Parcial HTMX `/participantes/buscar/?q=` (até 20 `<option>`) e um modal de cadastro rápido (`partials/participant_quick_modal.html`) para as fases 04 e 14.
- **03.7 Imagens** (`core/images.py`, `core/media.py`):
  - O Pillow confere a assinatura e o formato real, aceita até 2 MB e 40 megapixels, reduz para 512 px e regrava sem EXIF com nome UUID.
  - `/midia/imagem/<tipo>/<id>/` exige login e envia `Cache-Control: private` e `X-Content-Type-Options: nosniff`.
  - Trocar ou remover a foto apaga o arquivo antigo.
- **03.8 Admin**: `Genre` é editável. Os perfis artísticos (incluindo a lixeira), participantes, vínculos e perfis de usuário são somente leitura.
- **03.9 Busca**: `profiles/search.py` traz `search_profiles(user, termo)`, que devolve os perfis artísticos de que a pessoa é membro e os participantes que ela criou. O registro na busca global fica para a fase 04.
- **Também nesta fase:**
  - Itens "Artistas", "Participantes" e "Vínculos" no menu lateral.
  - Helper `core.forms.post_data` (DA-031).
  - As rotas novas foram adicionadas em `tests/test_protected_urls.py`.

## Decisões do agente

- **DA-023:** branch criada a partir da fase 02.
- **DA-024:** o slug é gerado na criação e não muda ao renomear; a lixeira conta para a unicidade.
- **DA-025:** o vínculo tem o estado `declined`, e o dono pode cancelar um convite pendente.
- **DA-026:** o onboarding fica em `accounts`; o middleware também libera `/conta/` e `/midia/`.
- **DA-027:** participantes são visíveis só para quem os criou.
- **DA-028:** a factory de testes cria contas com o onboarding concluído.
- **DA-029:** detalhes do tratamento e da entrega de imagens; os campos públicos já existem no modelo.
- **DA-030:** Admin somente leitura para dados de pessoas.
- **DA-031:** `post_data` no lugar de `request.POST or None`.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 192 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 395 passed; Total coverage: 99.36%
$ pre-commit run --all-files                        → todos os hooks Passed
$ python manage.py check --deploy --settings=config.settings.prod
  → 1 aviso esperado: security.W021 (SECURE_HSTS_PRELOAD=False, de propósito)
```

Testes obrigatórios e onde estão:

- Sinal e backfill: `test_models.py`.
- Slug único e reservado, dono único, lixeira e restauração: `test_models.py` e `test_artist_services.py`.
- 403 para membro e 404 para não membro: `test_artist_views.py` e `test_manager_links.py`.
- Máquina de estados, unicidade e "empresário não edita permissões": `test_manager_links.py`.
- Vínculo de participante: `test_participants.py`.
- Imagem falsa, tamanho, EXIF e redimensionamento: `apps/core/tests/test_images.py` e `test_profile_and_search.py`.
- Middleware: `apps/accounts/tests/test_onboarding.py`.

## Resultado do roteiro manual

Executado pelo agente via `runserver` e `curl`, com duas contas temporárias (apagadas no fim junto com a foto enviada).

| Passo | Resultado |
|---|---|
| Cadastrar a artista e abrir `/` | ok: 302 para `/bem-vindo/` |
| Passo 1 sem marcar nada | ok: "Escolha pelo menos uma função." (antes da DA-031 a mensagem não aparecia) |
| Passo 1 → passo 2 criando "Banda Roteiro" (Rock) → passo 3 → concluir | ok: 3 atalhos "em breve", vai para `/`; reabrir `/bem-vindo/` → `/` |
| Cadastrar o empresário, pular o passo 2 e concluir | ok |
| Perfil criado | ok: slug `banda-roteiro` |
| Artista convida o empresário (com "composições") | ok: o empresário vê o convite com "Aceitar" |
| Empresário aceita | ok: aparece em "Artistas que você gerencia" |
| Empresário tenta mudar as permissões | ok: 404 (não é membro do perfil) |
| Artista troca as permissões para métricas + financeiro | ok: `active False True True` |
| Artista revoga | ok: o empresário vê "Você ainda não gerencia nenhum artista."; a artista vê "Revogado em 19/12/2026 por Ana Artista." |
| Criar o participante "Mara Gerente" com o e-mail em maiúsculas | ok: sugestão "Vincular à conta de Mara Gerente" |
| Vincular | ok: "Vinculado" |
| Enviar como foto um arquivo `MZ…` chamado `.jpg` | ok: "O arquivo não é uma imagem válida." |
| Enviar uma foto JPG de 1600×1200 | ok: o topo usa `/midia/imagem/avatar/1/?v=…`, servida como `image/jpeg` em 512×384, com `private` e `nosniff`; sem login → 302 para o login |
| Telas nos dois temas, no navegador | **a pessoa confirma** |

## Pendências, riscos e backlog

- O convite de vínculo não gera aviso; o empresário precisa abrir `/vinculos/`. As notificações chegam na fase 17. Anotado no backlog.
- Contas criadas por `createsuperuser` também passam pelo assistente (o Admin continua liberado). Anotado no README.
- Nova ideia no backlog: recortar a foto em quadrado no navegador antes do envio.
- **Estado do Git:** a `main` local (com a fase 01) e as branches `fase/02-autenticacao` e `fase/03-perfis` **não foram enviadas** ao GitHub. A fase 03 está empilhada sobre a 02; integrar a 02 primeiro mantém o histórico linear.
