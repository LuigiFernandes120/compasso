# Modelo de dados

Contrato entre as fases. Nomes em inglês. Campos marcados com `?` aceitam nulo. Tipos “Decimal(14,2)” = dinheiro; “Decimal(5,2)” = percentual. Todo modelo herda de `TimeStampedModel` (`created_at`, `updated_at`) salvo indicação. Modelos com 🗑 usam exclusão lógica (`SoftDeleteModel`: `deleted_at?`, manager padrão oculta excluídos, `all_objects` mostra tudo, `purge_trash` remove definitivamente após 30 dias).

**Convenção de chaves estrangeiras para `User`:** `on_delete=models.PROTECT`. Usuários **nunca** são apagados fisicamente; a exclusão de conta (fase 19) **anonimiza** o registro, preservando históricos (comentários, versões, atividades, distribuições). Demais FKs: `CASCADE` para filhos que não fazem sentido sem o pai (seções da letra, versões de anexo, linhas de importação), `PROTECT` para referências financeiras (`RevenueEntry`, `RevenueDistribution`, `Expense`), `SET_NULL` para vínculos opcionais (`Composition.project`).

## Visão geral (relações principais)

```mermaid
erDiagram
    User ||--|| Profile : has
    User ||--o{ ArtistMember : joins
    ArtistProfile ||--o{ ArtistMember : has
    ArtistProfile ||--o{ ManagerLink : "managed by"
    Project ||--o{ Composition : groups
    Composition ||--o{ Membership : "access"
    Project ||--o{ Membership : "access"
    Composition ||--o{ LyricSection : has
    Composition ||--o{ CompositionVersion : snapshots
    Composition ||--o{ Attachment : has
    Attachment ||--o{ AttachmentVersion : versions
    Composition ||--o{ StageChange : history
    Composition ||--o{ Task : has
    Composition }o--o{ ArtistProfile : "performed by"
    Composition ||--o{ ReleaseTrack : "appears in"
    Release ||--o{ ReleaseTrack : tracklist
    Composition ||--o{ MetricEntry : metrics
    ArtistProfile ||--o{ MetricEntry : metrics
    Composition ||--o{ RightsSplit : splits
    RightsSplit ||--o{ RightsShare : shares
    Participant ||--o{ RightsShare : receives
    Composition ||--o{ RevenueEntry : revenue
    RevenueEntry ||--o{ RevenueDistribution : distributes
    Release ||--o{ Expense : costs
```

## apps/accounts
- **User** (`AbstractBaseUser` + `PermissionsMixin`): `email` (único, `USERNAME_FIELD`), `full_name`, `is_active`, `is_staff`, `onboarding_completed` (bool), `date_joined`, `terms_accepted_at?`, `terms_version`. Quem exclui a conta vira um registro anônimo (`docs/lgpd.md`). Sem `username`. `UserManager` com `create_user`/`create_superuser`. **Criar antes da primeira migration** (`AUTH_USER_MODEL = "accounts.User"`).

## apps/profiles
- **Profile**: `user` (1–1 `User`), `display_name`, `bio`, `avatar?`, `functions` (`ArrayField` de `artist|composer|producer|manager`).
- **Genre**: `name` (único), `slug`. Lista inicial semeada (migration de dados) e editável pelo administrador.
- **ArtistProfile** (🗑): `stage_name`, `slug` (único), `bio`, `photo?`, `genres` (M2M `Genre`), `is_public` (bool), flags públicas `show_bio`, `show_photo`, `show_genres`, `show_discography`, `show_links` (todas desligadas por padrão), `members` (M2M `User` por `ArtistMember`), `moderated_hidden`, `moderation_note`. Um perfil ocultado pela moderação não pode ser público (`CheckConstraint`).
- **ArtistMember**: `artist_profile`, `user`, `role` (`owner|member`). Exatamente um `owner` por perfil.
- **ManagerLink**: `artist_profile`, `manager` (User), `invited_by`, `responded_at?`, `revoked_at?`, `revoked_by?`, `status` (`pending|active|declined|revoked`), `can_view_compositions`, `can_view_metrics`, `can_view_finance`, `expense_members` (M2M `ArtistMember`: quem autorizou este empresário a ver as despesas pessoais).
- **Participant**: `name`, `email?`, `user?` (vínculo opcional com conta), `created_by`. Representa qualquer pessoa creditada ou titular de direitos (com ou sem conta). Nunca guarda CPF.
- **PlatformLink**: `platform` (FK `streaming.Platform`), `url`, alvo: `artist_profile?` **ou** `release?` **ou** `composition?` (exatamente um preenchido — `CheckConstraint`).

## apps/projects (colaboração e acesso)
- **Project** (🗑) — “coleção” opcional: `name`, `description`, `cover?`.
- **Membership**: alvo `composition?` **ou** `project?` (exatamente um — `CheckConstraint`), `user`, `role` (`owner|admin|editor|commenter|viewer`). Único por (alvo, user). Exatamente um `owner` por alvo (garantido em `services`, com teste).
- **Invitation**: alvo `composition?` **ou** `project?`, `email`, `role`, `token` (UUID4), `invited_by`, `status` (`pending|accepted|declined|expired|cancelled`), `expires_at` (7 dias), `accepted_by?`. Aceitar exige login com **o mesmo e-mail**; sem conta → cadastro e retorno ao convite.
- **Comment**: alvo genérico via `target_type`/`target_id` restrito a `composition|task|attachment` (validado em `services`), `author`, `body`, `edited_at?`. Sem marcação de tempo no áudio nesta versão.
- **ActivityLog**: `actor`, `verb` (`created|updated|deleted|restored|stage_changed|file_uploaded|version_created|member_added|...`), `composition?`, `project?`, `summary` (texto curto pt-BR), `data` (JSON), `created_at`. Escrito apenas via `projects.services.log_activity(...)`.

## apps/compositions
- **Composition** (🗑): `title`, `project?`, `genre?` (FK `Genre`), `tags` (M2M `Tag`), `status` (`draft|in_progress|finished|archived`, padrão `draft`), `composed_on` (date), `key` (ex. `C`, `C#m`, escolhas = 12 notas × maior/menor), `bpm?` (inteiro 20–300), `language`, `explicit` (bool), `isrc?` (validado por regex), `notes`, `references`, `current_stage` (ver `workflow`), `artist_profiles` (M2M — intérpretes/artistas), `created_by`.
- **Credit**: `composition`, `participant`, `role` (`composer|lyricist|performer|producer|arranger|other`). Créditos “quem fez o quê” (independente de direitos).
- **Tag**: `name` (único, minúsculas), `slug`.
- **LyricSection**: `composition`, `kind` (`intro|verse|pre_chorus|chorus|bridge|outro`), `label?` (ex. “Verso 2”), `text`, `position` (inteiro, ordem). A letra completa = seções ordenadas.
- **CompositionVersion**: `composition`, `number` (sequencial por composição), `note`, `author`, `snapshot` (JSON: metadados + seções + lista de anexos com número da versão), `created_at`. Imutável.
- **Attachment** (🗑): `composition`, `category` (`demo|instrumental|stem|master|cover|document|daw_project`), `title`, `created_by`.
- **AttachmentVersion**: `attachment`, `number`, `file` (`FileField` em `MEDIA_ROOT/compositions/<id>/<uuid>.<ext>`), `original_name`, `size`, `mime`, `note`, `uploaded_by`. Imutável. A última versão é a “atual”.

## apps/workflow
- **Stages** (constante em código, `enum`): `idea, composition, pre_production, recording, editing, mixing, mastering, finished, released` (ordem de 1 a 9).
- **StageChange**: `composition`, `from_stage?`, `to_stage`, `changed_by`, `changed_at`, `note`. Permite calcular tempo em cada etapa.
- **Task** (🗑): `composition`, `title`, `description`, `assignee?` (User), `due_date?`, `priority` (`low|medium|high`), `status` (`todo|doing|done`), `stage?` (etapa relacionada), `position` (ordem na coluna do Kanban), `completed_at?`, `created_by`.

## apps/releases
- **Release** (🗑): `title`, `kind` (`single|ep|album`), `artist_profile`, `release_date?`, `cover?`, `upc?`, `distributor` (texto livre), `status` (`planned|scheduled|released`), `notes`, `featured_artists` (M2M `ArtistProfile`).
- **ReleaseTrack**: `release`, `composition`, `position`. Único por (release, composition) e por (release, position).

## apps/streaming
- **Platform**: `slug`, `name`, `icon`. Semeada: `spotify, youtube_music, apple_music, deezer, amazon_music, soundcloud`.
- **MetricType** (enum): nível música — `streams, views, likes, saves, shares`; nível artista — `monthly_listeners, followers`.
- **MetricEntry**: alvo `composition?` **ou** `artist_profile?` (exatamente um), `platform`, `metric` (MetricType compatível com o alvo), `granularity` (`day|week|month`, padrão `month`), `period_start` (date; para `month` = dia 1; para `week` = segunda-feira), `value` (BigInteger ≥ 0, **valor do período**, não acumulado), `source` (`manual|import`), `import_batch?`, `created_by`. Duas restrições únicas parciais: (composition, platform, metric, granularity, period_start) e (artist_profile, platform, metric, granularity, period_start).
- **ImportBatch**: `user`, `file`, `original_name`, `status` (`uploaded|previewed|confirmed|undone|failed`; `uploaded` = aguardando colunas), `rows_total`, `rows_ok`, `rows_error`, `rows_replaced`, `confirmed_at?`, `undone_at?`.
- **ImportRow**: `batch`, `line_number`, `status` (`ok|replaced|error`), `error_message`, `entry?`, `previous_value?`, `previous_source`, `previous_batch?` (para desfazer substituições), `raw` (JSON com os campos já mapeados). Único por (batch, line_number).

## apps/rights
- **RightsSplit**: `composition`, `kind` (`authorship|master`), `effective_from` (date), `status` (`draft|pending_acceptance|active|superseded`), `created_by`. Divisão **vigente** em uma data = `active` mais recente com `effective_from <= data`. Histórico = todas. No máximo uma `active` e uma `pending_acceptance` por (composição, tipo, data) (DA-096).
- **RightsShare**: `split`, `participant`, `role` (`lyricist|melodist|arranger|performer|producer|label|other`), `percentage` Decimal(5,2) > 0, `acceptance` (`pending|accepted|declined|not_applicable`; `not_applicable` para participante sem conta), `responded_at?`. Soma por split **= 100,00** para sair de `draft`.
- **RevenueEntry**: `composition`, `revenue_type` (`master|publishing` → define qual divisão usar: `master` usa `master`, `publishing` usa `authorship`), `platform?`, `period_start`, `period_end`, `gross` Decimal(14,2), `distributor_fee` Decimal(14,2) padrão 0, `taxes` Decimal(14,2) padrão 0, `net` (calculado = gross − fee − taxes, **≥ 0**), `currency` (`BRL|USD`), `exchange_rate?` (BRL por 1 USD; obrigatório se USD), `notes`, `created_by`.
- **RevenueDistribution**: `entry`, `participant`, `percentage` (cópia da divisão usada), `amount` Decimal(14,2) (na moeda do lançamento), `amount_brl` Decimal(14,2), `status` (`pending|paid`), `paid_at?`, `receipt?` (arquivo), `receipt_name`. Um registro por participante, com os papéis somados (DA-104). Soma dos `amount` = `net` **exatamente** (maior resto).

## apps/finance
- **ExpenseCategory** (enum fixo): `studio, producer, marketing, video, equipment, other`.
- **Expense** (🗑): `owner` (User, quem registrou), `scope` (`personal|release|project`), `release?`, `project?`, `composition?`, `category`, `description`, `amount` Decimal(14,2) > 0, `date`, `paid_to?` (Participant), `receipt?`, `receipt_name`. Consistência escopo↔FK garantida em `clean()` e `CheckConstraint`.
- **Budget**: `release`, `category`, `planned_amount` ≥ 0. Único por (release, category); sem registro = sem previsão (DA-118).

## apps/notifications
- **Notification**: `recipient`, `actor?` (quem causou), `kind` (`task_assigned|task_due_soon|task_overdue|task_done|invitation|comment|stage_changed|manager_invited|manager_answered|rights_requested|rights_answered|payment`), `title`, `body`, `url`, `read_at?`, `created_at`, `dedupe_key?` (único por destinatário quando preenchido — evita avisos repetidos de prazo).

## apps/core
- `TimeStampedModel`, `SoftDeleteModel` + `SoftDeleteQuerySet`, utilitários de paginação, busca global (`unaccent` + `icontains`), templatetags (`money`, `role_badge`, `stage_badge`), comando `purge_trash`.
