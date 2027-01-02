# Segurança

Verificação da fase 20: o que foi conferido, como e com que resultado. O Compasso roda só localmente; a configuração de produção (`config/settings/prod.py`) existe para demonstrar uma base segura.

## Checklist

| Item | Resultado | Como foi conferido |
|---|---|---|
| CSRF em todo POST, inclusive HTMX | ok | `tests/test_csrf.py`: nenhum formulário sem token, nenhuma view isenta, e um POST do HTMX sem o cabeçalho recebe 403 |
| Acesso trocando o id na URL (IDOR) | ok | `tests/test_idor_sweep.py`: todas as rotas com argumento. Uma rota nova fora da tabela derruba o teste |
| Telas internas exigem login | ok | `tests/test_protected_urls.py` |
| Uploads | ok, com uma correção | Ver abaixo |
| Mídia só por view autenticada | ok | `MEDIA_ROOT` não tem URL; cada arquivo confere login e permissão |
| Mídia pública | ok | Só `/midia/publico/`, com as imagens que o artista liberou (`profiles/tests/test_public_pages.py`) |
| Cabeçalhos | ok | `core/tests/test_middleware.py`: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy` e CSP |
| Cookies em produção | ok | `Secure` na sessão e no CSRF; sessão `HttpOnly` |
| Senhas | ok | Os quatro validadores do Django: semelhança com os dados da conta, tamanho, senha comum e só números |
| Tentativas de login | ok | 5 erros em 15 minutos, por e-mail e IP, bloqueiam por 15 minutos; "esqueci a senha" aceita 5 pedidos por hora |
| Redirecionamento depois do login | ok | `next` só aceita endereço do próprio site |
| Texto dos usuários | ok | Escapado pelos templates. Os dois usos de `mark_safe` (comentários e comparação de versões) escapam antes |
| SQL | ok | Só pelo ORM; a única consulta escrita à mão é o `SELECT 1` de `/saude/` |
| Segredos no git | ok | `.env` ignorado; o repositório só tem o `.env.example` |
| Dependências | um aviso, que não nos afeta | Ver abaixo |

## Uploads

| Tipo | Limite | Conferência |
|---|---|---|
| Arquivos da composição | 100 MB | Extensão, assinatura do conteúdo e categoria |
| Comprovantes | 10 MB | PDF, PNG ou JPG, pelas mesmas regras |
| Fotos e capas | 2 MB | Regravadas pelo Pillow, no máximo 512 px, sem metadados |
| Planilhas de métricas | 5 MB e 20.000 linhas | Lidas em memória, sem executar fórmulas |

- O nome no disco é sorteado; o original nunca vira caminho.
- Um pedido acima do limite é recusado antes de o corpo ser lido.

**Corrigido nesta fase:** uma "bomba de descompressão" muito grande (arquivo pequeno que vira uma imagem gigantesca) fazia o envio de foto terminar em erro 500. Agora é recusada com mensagem no formulário. O Pillow também só tenta ler JPG, PNG e WebP.

## Content-Security-Policy

`ContentSecurityPolicyMiddleware` (`apps/core/middleware.py`) manda a política em todas as respostas. Só valem scripts servidos pelo próprio site: nada embutido no HTML, nem `eval`. Se alguém conseguisse injetar um `<script>`, ele não rodaria.

- O script do tema foi para um arquivo, e o HTMX roda com `allowEval: false`.
- Estilos embutidos continuam permitidos, porque o Chart.js e alguns templates usam o atributo `style`.
- A única exceção é a página de erro do modo de desenvolvimento, que usa scripts embutidos.

## `check --deploy`

`python manage.py check --deploy --settings=config.settings.prod`:

| Aviso | Explicação |
|---|---|
| `security.W009` (chave fraca) | Só aparece se a `SECRET_KEY` do `.env` tiver menos de 50 caracteres ou for a do exemplo. Com uma chave gerada como o README ensina, some. |
| `security.W021` (HSTS preload) | De propósito. Entrar na lista de preload dos navegadores é difícil de desfazer e só faz sentido com domínio próprio. |

## Dependências

Conferidas em 26/12/2026 com `uv pip list --outdated` e `uvx pip-audit`.

- **CVE-2026-137940 (Pillow 13.0.0):** uma divisão no `ImageMath` pode derrubar o processo. O projeto não usa esse módulo, e não há versão corrigida. Atualizar quando sair.
- **Django 5.2.20:** última versão da série LTS. A série 6 está fora da stack do projeto.
- `psycopg` e duas ferramentas de desenvolvimento têm versões menores mais novas, sem falha conhecida.

## Limitações conhecidas

- O bloqueio de login fica na memória do processo: reiniciar o servidor o zera, e com vários processos cada um contaria o seu. Num deploy, seria preciso um cache compartilhado.
- Não há segundo fator de autenticação nem confirmação de e-mail no cadastro.
- Os arquivos não passam por antivírus.
- Quem está logado e conhece o endereço de um avatar consegue abri-lo, mesmo sem trabalhar com a pessoa. É assim de propósito (DA-029).
