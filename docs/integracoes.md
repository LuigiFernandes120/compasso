# Integrações com plataformas de streaming

Hoje as métricas entram por registro manual e por planilha (D-041). **Nenhuma integração real existe**: o código traz só a interface para criá-las no futuro.

## Antes de implementar: verifique

As APIs públicas das plataformas costumam **não expor streams por faixa**. Esses números normalmente ficam nos painéis para artistas, que nem sempre têm API. Isso muda com o tempo e varia por plataforma.

Antes de escrever código, confirme na **documentação oficial** da plataforma:

- quais métricas a API informa, e para qual período;
- se o valor é do período ou acumulado (o Compasso guarda o **do período**, D-043);
- se os termos de uso permitem guardar os dados;
- limites de requisições e como obter credenciais.

Não extraia dados de páginas (scraping) no lugar de uma API.

## As peças

| Arquivo em `apps/streaming/providers/` | O que tem |
|---|---|
| `base.py` | `StreamingProvider` (contrato) e `MetricData` (um valor) |
| `registry.py` | `register`, `get_provider(slug)`, `all_providers()` |
| `stub.py` | provedor vazio das seis plataformas, com `is_configured()` sempre falso |

`python manage.py sync_metrics` lista os provedores e a situação de cada um. Ele ainda não busca dados.

## Como criar um provedor

1. Crie `apps/streaming/providers/<plataforma>.py`:

   ```python
   class ExampleProvider(StreamingProvider):
       slug = "spotify"  # o mesmo de Platform.slug
       display_name = "Spotify"
       capabilities = frozenset({MetricType.FOLLOWERS})  # só o que a API informa

       def is_configured(self):
           return bool(settings.SPOTIFY_CLIENT_ID and settings.SPOTIFY_CLIENT_SECRET)

       def fetch_metrics(
           self, target, start, end
       ): ...  # devolve MetricData; período sem dado não é devolvido
   ```

2. Registre-o em `StreamingConfig.ready()`, depois de `register_stubs()`, com `register(ExampleProvider(), replace=True)`.
3. Complete o `sync_metrics` para gravar cada `MetricData` com `services.set_metric`, em nome de alguém que possa editar o alvo. Será preciso uma origem nova em `MetricEntry.Source`.
4. Teste com respostas gravadas; os testes nunca acessam a rede.

## Credenciais

Ficam em variáveis de ambiente, no `.env` (que não vai para o git), e são lidas em `config/settings/base.py` com `env("SPOTIFY_CLIENT_ID", default="")`. Acrescente só o nome da variável, sem valor, ao `.env.example`. Nunca grave credenciais no banco nem no código.
