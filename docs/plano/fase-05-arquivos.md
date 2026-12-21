# Fase 05 — Arquivos e player de áudio

**Branch:** `fase/05-arquivos` · **Depende de:** fase 04 · **Tamanho:** L

## Objetivo
Anexar MP3, WAV, PDF, imagens e ZIP às composições com versões por anexo, validação rigorosa, entrega **somente por view autenticada** com suporte a `Range` e player de áudio no navegador.

## Leia antes
`docs/decisoes.md` (D-024, D-071, D-072), `docs/modelo-de-dados.md` (`Attachment`, `AttachmentVersion`), `AGENTS.md` §4 e §9.

## Tarefas

- [x] **05.1 Modelos e migrations**: `Attachment` (🗑) e `AttachmentVersion`. Caminho de gravação `compositions/<composition_id>/<uuid4>.<ext>` (nome original só em `original_name`). Configurar `MEDIA_ROOT` fora do repositório (já feito na fase 00) e **não** configurar `MEDIA_URL` público nem `static()` de mídia.
- [x] **05.2 Validação de upload** em `apps/compositions/uploads.py` (função pura, testável):
  - Extensões permitidas: `mp3, wav, pdf, png, jpg, jpeg, webp, zip`.
  - **Assinatura do arquivo** (lê os primeiros bytes): MP3 = `ID3` ou sincronismo de frame (`0xFF` + `0xE0` mascarado); WAV = `RIFF....WAVE`; PDF = `%PDF-`; PNG = `\x89PNG`; JPEG = `\xFF\xD8\xFF`; WebP = `RIFF....WEBP`; ZIP = `PK\x03\x04`. Extensão e assinatura devem concordar.
  - Compatibilidade **categoria × tipo**: `demo/instrumental/stem/master` → mp3|wav; `cover` → imagens; `document` → pdf; `daw_project` → zip.
  - Tamanho máximo **100 MB** (`settings.MAX_UPLOAD_BYTES`), verificado também pelo cabeçalho `Content-Length` antes de processar. Mensagens em pt-BR.
  - Imagens: abrir com Pillow para garantir que decodifica.
- [x] **05.3 Serviços**: `upload_new_attachment`, `upload_new_version` (número = máximo + 1, com `select_for_update` no anexo), `trash_attachment`, `restore_attachment`. Calcular `size` e `mime` a partir do conteúdo (não do cliente).
- [x] **05.4 View de mídia autenticada** `/midia/arquivo/<version_id>/`:
  - Exige `VIEW` na composição (404 se não visível).
  - Resposta com `Accept-Ranges: bytes`, `Content-Type` correto, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline` para áudio/PDF/imagem e `attachment` para ZIP; `?download=1` força download com o nome original.
  - Implementar `core.http.ranged_file_response(request, path, content_type)`: aceita **um** intervalo (`bytes=a-b`, `bytes=a-`, `bytes=-n`), responde **206** com `Content-Range`, **416** para intervalo inválido, **200** completo sem `Range`. Ler em blocos de 64 KB, sem carregar o arquivo na memória.
- [x] **05.5 Aba “Arquivos”** (registrar no registro de abas):
  - Lista agrupada por categoria; cada anexo mostra título, versão atual, tamanho, quem enviou e quando.
  - **Player** `<audio controls preload="metadata">` para MP3/WAV apontando para a view de mídia; PDF e imagens abrem em nova aba; ZIP baixa.
  - Formulário de upload (HTMX): novo anexo (categoria, título, arquivo, nota) ou **nova versão** de um anexo existente.
  - Histórico de versões do anexo (número, data, autor, nota, tamanho) com download de qualquer versão.
  - Excluir anexo (lixeira) com confirmação; restaurar pela lixeira geral (registrar `Attachment`).
  - Mostrar espaço total usado pela composição.
- [x] **05.6 Limpeza**: ao excluir **definitivamente** um anexo (purge), remover os arquivos físicos de todas as versões (sinal/`purge` explícito, tolerando arquivo ausente). Comando `check_media_orphans` (somente leitura) lista arquivos em `MEDIA_ROOT` sem registro.
- [x] **05.7 Configurações**: `FILE_UPLOAD_MAX_MEMORY_SIZE` = 5 MB (arquivos maiores vão para disco temporário), `FILE_UPLOAD_PERMISSIONS = 0o640`.

## Critérios de aceite
- Enviar um MP3 e um WAV, tocar no navegador e **avançar a barra de tempo** (prova de que `Range` funciona).
- Arquivo `.txt` renomeado para `.mp3` é rejeitado; arquivo acima de 100 MB é rejeitado com mensagem clara.
- Enviar nova versão mantém a antiga disponível; a “atual” é a mais recente.
- Usuário sem acesso à composição recebe 404 ao abrir a URL do arquivo (e nenhuma URL pública de mídia existe).

## Testes obrigatórios
- Validação: cada assinatura válida; extensão × assinatura divergentes; categoria × tipo; tamanho (limite exato e +1 byte); imagem corrompida.
- `ranged_file_response`: sem Range (200), `a-b`, `a-`, `-n`, intervalo além do fim (ajusta), inválido (416), múltiplos intervalos (ignora e devolve 200), cabeçalhos corretos, leitura em blocos.
- Permissões: 404 para sem acesso; propriedade provisória (fase 04).
- Numeração de versões sob criação sequencial; arquivo físico removido no purge; orfãos listados.
- Path traversal: nome original malicioso (`../../x.mp3`) não afeta o caminho de gravação.
- `MEDIA_ROOT` de teste em diretório temporário (fixture) — nenhum arquivo vaza para o repositório.

## Verificação
Definição de pronto. Extra: `git status` não pode listar arquivos de mídia.

## Roteiro de teste manual
Subir áudio demo (gere um WAV curto com Python se não tiver), tocar, buscar no meio; subir nova versão; tentar subir `.exe`; abrir a URL do arquivo em janela anônima (deve ir ao login).

## Fora de escopo
Forma de onda (backlog), versionamento da composição (fase 06), comentários em arquivo (fase 08).

## Ao terminar
Relatório `docs/relatorios/fase-05.md`, commit e **parar para revisão**.
