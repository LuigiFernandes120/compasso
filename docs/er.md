# Diagrama entidade-relacionamento

> Arquivo gerado por `python scripts/generate_er.py`. Não edite à mão: mude os modelos e gere de
> novo. O significado de cada campo e as regras estão em [`modelo-de-dados.md`](modelo-de-dados.md).

Como ler: `PK` é a chave primária, `FK` uma chave estrangeira e `UK` um valor único; `"nulo"`
marca o campo que aceita ficar vazio no banco. Uma entidade desenhada sem campos pertence a outro
app e aparece só pela ligação. Todas as tabelas têm `id`, e quase todas `created_at` e
`updated_at`, omitidos dos diagramas.

São 35 modelos em 10 apps, com 78 ligações.

## Visão geral

Só as ligações dentro do domínio; as chaves para `User` (quem criou, quem mudou) ficam
nos diagramas de cada app.

```mermaid
erDiagram
    ArtistProfile }o--o{ Genre : genres
    ArtistProfile }o--o{ User : members
    ArtistProfile ||--o{ ArtistMember : artist_profile
    ArtistProfile ||--o{ ManagerLink : artist_profile
    ManagerLink }o--o{ ArtistMember : expense_members
    Platform ||--o{ PlatformLink : platform
    ArtistProfile |o--o{ PlatformLink : artist_profile
    Release |o--o{ PlatformLink : release
    Composition |o--o{ PlatformLink : composition
    Composition |o--o{ Membership : composition
    Project |o--o{ Membership : project
    Composition |o--o{ Invitation : composition
    Project |o--o{ Invitation : project
    Composition |o--o{ ActivityLog : composition
    Project |o--o{ ActivityLog : project
    Project |o--o{ Composition : project
    Genre |o--o{ Composition : genre
    Composition }o--o{ Tag : tags
    Composition }o--o{ ArtistProfile : artist_profiles
    Composition ||--o{ Credit : composition
    Participant ||--o{ Credit : participant
    Composition ||--o{ LyricSection : composition
    Composition ||--o{ Attachment : composition
    Attachment ||--o{ AttachmentVersion : attachment
    Composition ||--o{ CompositionVersion : composition
    Composition ||--o{ StageChange : composition
    Composition ||--o{ Task : composition
    ArtistProfile ||--o{ Release : artist_profile
    Release }o--o{ ArtistProfile : featured_artists
    Release ||--o{ ReleaseTrack : release
    Composition ||--o{ ReleaseTrack : composition
    Composition |o--o{ MetricEntry : composition
    ArtistProfile |o--o{ MetricEntry : artist_profile
    Platform ||--o{ MetricEntry : platform
    ImportBatch |o--o{ MetricEntry : import_batch
    ImportBatch ||--o{ ImportRow : batch
    MetricEntry |o--o{ ImportRow : entry
    ImportBatch |o--o{ ImportRow : previous_batch
    Composition ||--o{ RightsSplit : composition
    RightsSplit ||--o{ RightsShare : split
    Participant ||--o{ RightsShare : participant
    Composition ||--o{ RevenueEntry : composition
    Platform |o--o{ RevenueEntry : platform
    RevenueEntry ||--o{ RevenueDistribution : entry
    Participant ||--o{ RevenueDistribution : participant
    Release |o--o{ Expense : release
    Project |o--o{ Expense : project
    Composition |o--o{ Expense : composition
    Participant |o--o{ Expense : paid_to
    Release ||--o{ Budget : release
```

## apps/accounts

```mermaid
erDiagram
    User {
        Char password
        DateTime last_login "nulo"
        Boolean is_superuser
        Char email UK
        Char full_name
        Boolean is_active
        Boolean is_staff
        Boolean onboarding_completed
        DateTime date_joined
        DateTime terms_accepted_at "nulo"
        Char terms_version
    }
    User }o--o{ Group : groups
    User }o--o{ Permission : user_permissions
```

## apps/profiles

```mermaid
erDiagram
    Profile {
        OneToOne user FK
        Char display_name
        Text bio
        File avatar
        Array functions
    }
    Genre {
        Char name UK
        Slug slug UK
    }
    ArtistProfile {
        DateTime deleted_at "nulo"
        Char stage_name
        Slug slug UK
        Text bio
        File photo
        Boolean is_public
        Boolean show_photo
        Boolean show_bio
        Boolean show_genres
        Boolean show_discography
        Boolean show_links
        Boolean moderated_hidden
        Text moderation_note
    }
    ArtistMember {
        ForeignKey artist_profile FK
        ForeignKey user FK
        Char role
    }
    ManagerLink {
        ForeignKey artist_profile FK
        ForeignKey manager FK
        Char status
        Boolean can_view_compositions
        Boolean can_view_metrics
        Boolean can_view_finance
        ForeignKey invited_by FK
        DateTime responded_at "nulo"
        DateTime revoked_at "nulo"
        ForeignKey revoked_by FK "nulo"
    }
    Participant {
        Char name
        Char email
        ForeignKey user FK "nulo"
        ForeignKey created_by FK
    }
    PlatformLink {
        ForeignKey platform FK
        Char url
        ForeignKey artist_profile FK "nulo"
        ForeignKey release FK "nulo"
        ForeignKey composition FK "nulo"
    }
    User ||--o| Profile : user
    ArtistProfile }o--o{ Genre : genres
    ArtistProfile }o--o{ User : members
    ArtistProfile ||--o{ ArtistMember : artist_profile
    User ||--o{ ArtistMember : user
    ArtistProfile ||--o{ ManagerLink : artist_profile
    User ||--o{ ManagerLink : manager
    User ||--o{ ManagerLink : invited_by
    User |o--o{ ManagerLink : revoked_by
    ManagerLink }o--o{ ArtistMember : expense_members
    User |o--o{ Participant : user
    User ||--o{ Participant : created_by
    Platform ||--o{ PlatformLink : platform
    ArtistProfile |o--o{ PlatformLink : artist_profile
    Release |o--o{ PlatformLink : release
    Composition |o--o{ PlatformLink : composition
```

## apps/projects

```mermaid
erDiagram
    Project {
        DateTime deleted_at "nulo"
        Char name
        Text description
        File cover
    }
    Membership {
        ForeignKey composition FK "nulo"
        ForeignKey project FK "nulo"
        Char role
        ForeignKey user FK
    }
    Invitation {
        ForeignKey composition FK "nulo"
        ForeignKey project FK "nulo"
        Char role
        Char email
        UUID token UK
        ForeignKey invited_by FK
        Char status
        DateTime expires_at
        ForeignKey accepted_by FK "nulo"
    }
    Comment {
        Char target_type
        PositiveBigInteger target_id
        ForeignKey author FK
        Text body
        DateTime edited_at "nulo"
    }
    ActivityLog {
        ForeignKey actor FK
        Char verb
        ForeignKey composition FK "nulo"
        ForeignKey project FK "nulo"
        Char summary
        JSON data
    }
    Composition |o--o{ Membership : composition
    Project |o--o{ Membership : project
    User ||--o{ Membership : user
    Composition |o--o{ Invitation : composition
    Project |o--o{ Invitation : project
    User ||--o{ Invitation : invited_by
    User |o--o{ Invitation : accepted_by
    User ||--o{ Comment : author
    User ||--o{ ActivityLog : actor
    Composition |o--o{ ActivityLog : composition
    Project |o--o{ ActivityLog : project
```

## apps/compositions

```mermaid
erDiagram
    Tag {
        Char name UK
        Slug slug UK
    }
    Composition {
        DateTime deleted_at "nulo"
        Char title
        ForeignKey project FK "nulo"
        ForeignKey genre FK "nulo"
        Char status
        Date composed_on
        Char key
        PositiveSmallInteger bpm "nulo"
        Char language
        Boolean explicit
        Char isrc
        Text notes
        Text references
        Char current_stage
        ForeignKey created_by FK
    }
    Credit {
        ForeignKey composition FK
        ForeignKey participant FK
        Char role
    }
    LyricSection {
        ForeignKey composition FK
        Char kind
        Char label
        Text text
        PositiveInteger position
    }
    Attachment {
        DateTime deleted_at "nulo"
        ForeignKey composition FK
        Char category
        Char title
        ForeignKey created_by FK
    }
    AttachmentVersion {
        ForeignKey attachment FK
        PositiveInteger number
        File file
        Char original_name
        PositiveBigInteger size
        Char mime
        Char note
        ForeignKey uploaded_by FK
    }
    CompositionVersion {
        ForeignKey composition FK
        PositiveInteger number
        Char note
        ForeignKey author FK
        JSON snapshot
    }
    Project |o--o{ Composition : project
    Genre |o--o{ Composition : genre
    User ||--o{ Composition : created_by
    Composition }o--o{ Tag : tags
    Composition }o--o{ ArtistProfile : artist_profiles
    Composition ||--o{ Credit : composition
    Participant ||--o{ Credit : participant
    Composition ||--o{ LyricSection : composition
    Composition ||--o{ Attachment : composition
    User ||--o{ Attachment : created_by
    Attachment ||--o{ AttachmentVersion : attachment
    User ||--o{ AttachmentVersion : uploaded_by
    Composition ||--o{ CompositionVersion : composition
    User ||--o{ CompositionVersion : author
```

## apps/workflow

```mermaid
erDiagram
    StageChange {
        ForeignKey composition FK
        Char from_stage
        Char to_stage
        ForeignKey changed_by FK
        DateTime changed_at
        Char note
    }
    Task {
        DateTime deleted_at "nulo"
        ForeignKey composition FK
        Char title
        Text description
        ForeignKey assignee FK "nulo"
        Date due_date "nulo"
        Char priority
        Char status
        Char stage
        PositiveInteger position
        DateTime completed_at "nulo"
        ForeignKey created_by FK
    }
    Composition ||--o{ StageChange : composition
    User ||--o{ StageChange : changed_by
    Composition ||--o{ Task : composition
    User |o--o{ Task : assignee
    User ||--o{ Task : created_by
```

## apps/releases

```mermaid
erDiagram
    Release {
        DateTime deleted_at "nulo"
        Char title
        Char kind
        ForeignKey artist_profile FK
        Date release_date "nulo"
        File cover
        Char upc
        Char distributor
        Char status
        Text notes
    }
    ReleaseTrack {
        ForeignKey release FK
        ForeignKey composition FK
        PositiveSmallInteger position
    }
    ArtistProfile ||--o{ Release : artist_profile
    Release }o--o{ ArtistProfile : featured_artists
    Release ||--o{ ReleaseTrack : release
    Composition ||--o{ ReleaseTrack : composition
```

## apps/streaming

```mermaid
erDiagram
    Platform {
        Slug slug UK
        Char name UK
        Char icon
    }
    MetricEntry {
        ForeignKey composition FK "nulo"
        ForeignKey artist_profile FK "nulo"
        ForeignKey platform FK
        Char metric
        Char granularity
        Date period_start
        PositiveBigInteger value
        Char source
        ForeignKey import_batch FK "nulo"
        ForeignKey created_by FK
    }
    ImportBatch {
        ForeignKey user FK
        File file
        Char original_name
        Char status
        PositiveInteger rows_total
        PositiveInteger rows_ok
        PositiveInteger rows_error
        PositiveInteger rows_replaced
        DateTime confirmed_at "nulo"
        DateTime undone_at "nulo"
    }
    ImportRow {
        ForeignKey batch FK
        PositiveInteger line_number
        Char status
        Text error_message
        JSON raw
        ForeignKey entry FK "nulo"
        PositiveBigInteger previous_value "nulo"
        Char previous_source
        ForeignKey previous_batch FK "nulo"
    }
    Composition |o--o{ MetricEntry : composition
    ArtistProfile |o--o{ MetricEntry : artist_profile
    Platform ||--o{ MetricEntry : platform
    ImportBatch |o--o{ MetricEntry : import_batch
    User ||--o{ MetricEntry : created_by
    User ||--o{ ImportBatch : user
    ImportBatch ||--o{ ImportRow : batch
    MetricEntry |o--o{ ImportRow : entry
    ImportBatch |o--o{ ImportRow : previous_batch
```

## apps/rights

```mermaid
erDiagram
    RightsSplit {
        ForeignKey composition FK
        Char kind
        Date effective_from
        Char status
        ForeignKey created_by FK
    }
    RightsShare {
        ForeignKey split FK
        ForeignKey participant FK
        Char role
        Decimal percentage
        Char acceptance
        DateTime responded_at "nulo"
    }
    RevenueEntry {
        ForeignKey composition FK
        Char revenue_type
        ForeignKey platform FK "nulo"
        Date period_start
        Date period_end
        Decimal gross
        Decimal distributor_fee
        Decimal taxes
        Decimal net
        Char currency
        Decimal exchange_rate "nulo"
        Text notes
        ForeignKey created_by FK
    }
    RevenueDistribution {
        ForeignKey entry FK
        ForeignKey participant FK
        Decimal percentage
        Decimal amount
        Decimal amount_brl
        Char status
        Date paid_at "nulo"
        File receipt
        Char receipt_name
    }
    Composition ||--o{ RightsSplit : composition
    User ||--o{ RightsSplit : created_by
    RightsSplit ||--o{ RightsShare : split
    Participant ||--o{ RightsShare : participant
    Composition ||--o{ RevenueEntry : composition
    Platform |o--o{ RevenueEntry : platform
    User ||--o{ RevenueEntry : created_by
    RevenueEntry ||--o{ RevenueDistribution : entry
    Participant ||--o{ RevenueDistribution : participant
```

## apps/finance

```mermaid
erDiagram
    Expense {
        DateTime deleted_at "nulo"
        ForeignKey owner FK
        Char scope
        ForeignKey release FK "nulo"
        ForeignKey project FK "nulo"
        ForeignKey composition FK "nulo"
        Char category
        Char description
        Decimal amount
        Date date
        ForeignKey paid_to FK "nulo"
        File receipt
        Char receipt_name
    }
    Budget {
        ForeignKey release FK
        Char category
        Decimal planned_amount
    }
    User ||--o{ Expense : owner
    Release |o--o{ Expense : release
    Project |o--o{ Expense : project
    Composition |o--o{ Expense : composition
    Participant |o--o{ Expense : paid_to
    Release ||--o{ Budget : release
```

## apps/notifications

```mermaid
erDiagram
    Notification {
        ForeignKey recipient FK
        ForeignKey actor FK "nulo"
        Char kind
        Char title
        Char body
        Char url
        DateTime read_at "nulo"
        Char dedupe_key
    }
    User ||--o{ Notification : recipient
    User |o--o{ Notification : actor
```
