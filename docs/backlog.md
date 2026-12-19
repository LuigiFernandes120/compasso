# Backlog

Ideias que surgiram durante as fases e ficaram fora do escopo. Cada item diz de onde veio.

| Origem | Ideia |
|---|---|
| Fase 01 | Trocar o `{% query_string %}` próprio pelo `{% querystring %}` nativo do Django 5.2 (mesmo comportamento), se a pessoa preferir menos código próprio. |
| Fase 01 | Content-Security-Policy: hoje há um script inline (tema) e o HTMX injeta estilo inline; uma CSP estrita exigiria nonce no script e `htmx.config.includeIndicatorStyles = false`. Só faz sentido se houver deploy. |
| Fase 02 | Limitar também os pedidos de "esqueci a senha" por IP (hoje só o login é limitado), para evitar uso do formulário como disparador de e-mails. |
| Fase 02 | Permitir trocar o e-mail da conta (com confirmação no endereço novo). |
