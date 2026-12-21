# Relatório da fase 05 — Arquivos e player de áudio

- **Data:** 21/12/2026
- **Branch:** `fase/05-arquivos`, criada a partir da `main` em `75091ba` (fases 02, 03 e 04 integradas a pedido da pessoa).
- **Último commit:** o commit final da fase (`docs: add phase 05 report and agent decisions`); ver `git log -1`.

## O que foi entregue

- **Modelos:** `Attachment` (com lixeira) e `AttachmentVersion` (imutável). Os arquivos são gravados em `compositions/<id>/<uuid>.<ext>`; o nome original fica só no banco.
- **Validação** (`uploads.py`): extensão, assinatura, categoria, tamanho e, em imagens, se ela abre.
- **Entrega** em `/midia/arquivo/<id>/`: exige acesso à composição e aceita `Range` (`core.http.ranged_file_response`), lendo em blocos de 64 KB.
- **Aba Arquivos:** lista por categoria, player, envio com progresso, novas versões, histórico, exclusão e espaço usado.
- **Limpeza:** a exclusão definitiva apaga os arquivos de todas as versões; o comando `check_media_orphans` lista arquivos sem registro.
- **Configurações:** limite de 100 MB, 5 MB em memória e permissões `0640`.

## Decisões do agente

- **DA-039:** o limite é conferido no navegador, num middleware antes do CSRF e no arquivo.
- **DA-040:** checagem mais rígida de MP3; capas guardadas no original.
- **DA-041:** tratamento de `Range` e de cache.
- **DA-042:** quem exclui e quem restaura arquivos; lixeira e espaço usado.
- **DA-043:** versões imutáveis, limpeza por sinal e conferência de todos os campos de arquivo.

## Resultado da Definição de pronto

```
$ ruff check .                                      → All checks passed!
$ ruff format --check .                             → 222 files already formatted
$ python manage.py check                            → System check identified no issues (0 silenced).
$ python manage.py makemigrations --check --dry-run → No changes detected
$ pytest --cov=apps --cov-fail-under=70             → 714 passed; Total coverage: 99%
$ python manage.py check --deploy --settings=config.settings.prod
  → 1 aviso esperado: security.W021
$ git status                                        → nenhum arquivo de mídia
```

O pytest rodou em três partes paralelas, com a cobertura somada. O `pre-commit` não foi executado nesta máquina.

## Resultado do roteiro manual

Executado pelo agente num Chrome real sem janela, controlado por script, com o `runserver`, um banco separado (já removido) e mídia em pasta temporária.

| Passo | Resultado |
|---|---|
| Enviar um WAV de 20 s | ok: o player aparece com a duração certa |
| Avançar para 12 s e tocar | ok: continua a partir de 12 s; pedido com `Range` → 206 |
| Enviar uma nova versão | ok: "Versão 2"; o histórico mostra as duas |
| Enviar `.exe` e texto renomeado para `.mp3` | ok: recusados com o motivo |
| Enviar um arquivo de 101 MB | ok: recusado antes do envio, com mensagem |
| Excluir com confirmação | ok |
| Abrir a URL do arquivo sem login | ok: vai para a tela de login |
| Pendência da fase 04: arrastar seções da letra com o mouse | ok: a ordem se mantém ao recarregar |
| Tocar um MP3 real e conferir a tela no tema claro | **a pessoa confirma** (nos testes, o MP3 é só um arquivo mínimo) |

## Pendências, riscos e backlog

- Enviados ao backlog: forma de onda no player; formato de números em navegador em inglês.
- Apagar um arquivo da lixeira não tem volta, e `MEDIA_ROOT` não faz parte de nenhum backup.
