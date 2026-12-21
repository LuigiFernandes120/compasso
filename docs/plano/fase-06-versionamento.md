# Fase 06 — Versionamento da composição

**Branch:** `fase/06-versionamento` · **Depende de:** fase 05 · **Tamanho:** M

## Objetivo
Criar versões **manuais, com nota**, de letra, metadados e arquivos; comparar duas versões lado a lado com diferenças destacadas; restaurar uma versão anterior sem perder o que existe hoje.

## Leia antes
`docs/decisoes.md` (D-025), `docs/modelo-de-dados.md` (`CompositionVersion`), `docs/permissoes.md` §3 (`CREATE_VERSION`).

## Tarefas

- [x] **06.1 Modelo** `CompositionVersion` (imutável: sem edição; `save()` só na criação) e migration.
- [x] **06.2 Snapshot** em `compositions/snapshots.py`: `build_snapshot(composition) -> dict` (JSON) contendo
  - metadados (`title, status, genre, tags, composed_on, key, bpm, language, explicit, isrc, notes, references, current_stage, artist_profile_ids`),
  - créditos (participante, função),
  - seções da letra ordenadas (`kind, label, text`),
  - anexos vivos com `attachment_id, title, category, version_number` (a **referência**, não o arquivo).
  Função pura e determinística (chaves ordenadas) para facilitar comparação.
- [x] **06.3 Serviço** `create_version(composition, author, note)`:
  - `transaction.atomic` + `select_for_update` na composição; `number = último + 1`.
  - Nota obrigatória (mínimo 3 caracteres).
  - Impede versão idêntica à anterior (compara snapshots) com mensagem “Nada mudou desde a versão N”.
- [x] **06.4 Aba “Versões”**: lista (número, data, autor, nota, resumo do que mudou desde a anterior — ex.: “letra, BPM”), botão “Salvar nova versão” (modal com nota), detalhe de uma versão (somente leitura, mostrando letra, metadados, anexos referenciados).
- [x] **06.5 Comparação** `/composicoes/<id>/versoes/comparar/?a=<n>&b=<n|atual>`:
  - Seleção de duas versões (ou “estado atual”); padrão = versão mais recente × atual.
  - **Metadados:** tabela campo | antes | depois, destacando só o que mudou.
  - **Letra:** alinhar as seções por posição/tipo e comparar linha a linha com `difflib.SequenceMatcher`; exibir **duas colunas** (antes/depois) com linhas adicionadas, removidas e alteradas coloradas (classes CSS que funcionam nos dois temas); mudanças dentro de uma linha destacam as palavras alteradas. Escrever o renderizador próprio em `compositions/diff.py` (saída HTML escapada e testável).
  - **Anexos:** adicionados, removidos e com versão alterada.
  - Seções reordenadas aparecem como “movida de X para Y”.
- [x] **06.6 Restauração** `restore_version(version, actor)`:
  1. Cria automaticamente uma versão de **segurança** do estado atual com nota “Antes de restaurar a versão N” (se houver mudanças).
  2. Reaplica metadados, créditos, tags e seções da versão escolhida.
  3. Para anexos cuja versão referenciada é **mais antiga** que a atual: cria **nova** `AttachmentVersion` copiando o arquivo antigo (nota “Restaurada da versão X”); anexos excluídos que existiam são restaurados da lixeira; anexos criados depois **não** são removidos.
  4. Cria uma nova versão final com nota “Restaurada a partir da versão N”.
  Confirmação em modal explicando exatamente isso. Tudo atômico.
- [x] **06.7 Permissões:** criar/restaurar versão = `CREATE_VERSION`; ver/comparar = `VIEW`.

## Critérios de aceite
- Salvar v1, alterar letra e BPM, salvar v2; comparar v1×v2 mostra exatamente as linhas e campos alterados.
- Restaurar v1 devolve letra e BPM de v1, e **as versões v2 e a de segurança continuam existindo**.
- Salvar versão sem mudanças é recusado.
- Duas pessoas salvando versão ao mesmo tempo nunca geram o mesmo número.

## Testes obrigatórios
- `build_snapshot` determinístico; mudar a ordem das tags não altera o snapshot.
- `create_version`: numeração, nota obrigatória, bloqueio de versão idêntica; concorrência (duas threads/transações) sem duplicar número.
- Diff: linha adicionada/removida/alterada, seção movida, texto vazio, HTML escapado (conteúdo com `<script>` aparece como texto).
- Restauração: metadados, tags, créditos, seções; anexos antigos copiados; anexo excluído restaurado; anexo novo preservado; versão de segurança criada; atomicidade (falha no meio não deixa estado parcial).
- Permissões: viewer vê e compara mas não cria/restaura (403).

## Verificação
Definição de pronto.

## Roteiro de teste manual
Executar o cenário do primeiro critério de aceite e restaurar; abrir a comparação nos dois temas.

## Fora de escopo
Restaurar arquivos físicos apagados definitivamente, histórico por usuário (fase 08, log de atividades).

## Ao terminar
Relatório `docs/relatorios/fase-06.md`, commit e **parar para revisão**.
