# ER Diagrams — Issue Tracker

Part of LLD.md, section 3.5. GitLab renders the Mermaid blocks; PNG exports are attached alongside.

**How to read them**
- Solid line: a real foreign key inside one database.
- Dashed line: a reference by ID only. The ID belongs to another service's database (or, inside `notify_db`, to a replicated copy), so no foreign key is enforced. Each service keeps itself in step through events.
- Crow's-foot ends: `||` exactly one, `|o` zero or one, `o{` zero or many.
- `outbox` (Auth, Issue) and `processed_events` (Notification) are infrastructure tables, left out of the overview.

## 1 Overview: all services (keys only)
Each box belongs to one database:
- `auth_db`: USERS
- `issue_db`: PROJECTS, ISSUES, SPRINTS, ISSUE_LINKS
- `activity_db`: TIMELINE_ENTRIES
- `notify_db`: RECIPIENTS, WATCHERS, NOTIFICATIONS

```mermaid
erDiagram
    %% auth_db
    USERS {
        uuid id PK
        varchar username UK
        user_status status
    }
    %% issue_db
    PROJECTS {
        uuid id PK
        varchar key UK
        uuid created_by "ref users.id (no FK)"
    }
    ISSUES {
        uuid id PK
        uuid project_id FK
        uuid parent_id FK
        uuid sprint_id FK
        uuid reporter_id "ref users.id (no FK)"
        uuid assignee_id "ref users.id (no FK)"
    }
    SPRINTS {
        uuid id PK
        uuid project_id FK
    }
    ISSUE_LINKS {
        uuid id PK
        uuid issue_a_id FK
        uuid issue_b_id FK
    }
    %% activity_db
    TIMELINE_ENTRIES {
        uuid id PK
        uuid issue_id "ref issues.id (no FK)"
        uuid actor_id "ref users.id (no FK)"
    }
    %% notify_db
    RECIPIENTS {
        uuid user_id PK "copy of users.id"
    }
    WATCHERS {
        uuid issue_id PK "ref issues.id (no FK)"
        uuid user_id PK "ref recipients.user_id"
    }
    NOTIFICATIONS {
        uuid id PK
        uuid recipient_id "ref recipients.user_id"
        uuid issue_id "ref issues.id (no FK)"
        uuid actor_id "ref users.id (no FK)"
    }

    PROJECTS ||--o{ ISSUES : contains
    PROJECTS ||--o{ SPRINTS : has
    SPRINTS |o--o{ ISSUES : "plans"
    ISSUES |o--o{ ISSUES : "parent of"
    ISSUES ||--o{ ISSUE_LINKS : "side A"
    ISSUES ||--o{ ISSUE_LINKS : "side B"

    USERS ||..o{ PROJECTS : "creates"
    USERS ||..o{ ISSUES : "reports / assigned"
    ISSUES ||..o{ TIMELINE_ENTRIES : "has timeline"
    USERS ||..o{ TIMELINE_ENTRIES : "acts"
    USERS ||..|| RECIPIENTS : "replicated via user.* events"
    RECIPIENTS ||..o{ WATCHERS : watches
    RECIPIENTS ||..o{ NOTIFICATIONS : receives
    ISSUES ||..o{ WATCHERS : "watched by"
    ISSUES ||..o{ NOTIFICATIONS : "about"
```

## 2 `auth_db`
```mermaid
erDiagram
    USERS {
        uuid id PK
        varchar username UK "64; API allows 3-30; tombstone deleted-id"
        varchar email UK "254, nullable, lowercased"
        varchar display_name "100, nullable"
        varchar password_hash "argon2"
        user_status status "active | disabled | deleted"
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at "nullable"
    }
    OUTBOX {
        uuid id PK
        uuid event_id UK
        varchar type "user.registered | user.updated | user.deleted"
        jsonb payload "full event envelope"
        timestamptz created_at
        timestamptz published_at "nullable"
    }
```

## 3 `issue_db`
```mermaid
erDiagram
    PROJECTS {
        uuid id PK
        varchar key UK "2-10 uppercase letters"
        varchar name "100"
        int issue_counter "default 0, atomic increment"
        uuid created_by "Auth user id"
        timestamptz created_at
    }
    ISSUES {
        uuid id PK
        uuid project_id FK
        int number "unique with project_id"
        varchar key UK "e.g. SCRUM-12"
        issue_type type "task | story | bug"
        varchar title "1-200"
        text description "nullable, max 10000"
        issue_status status "todo | in_progress | in_review | done"
        issue_priority priority "none | low | medium | high"
        uuid reporter_id "Auth user id"
        uuid assignee_id "Auth user id, nullable"
        uuid parent_id FK "nullable, one level, immutable"
        uuid sprint_id FK "nullable"
        text_array labels "max 10, lowercase"
        numeric story_points "nullable, >= 0"
        date start_date "nullable, <= due_date"
        date due_date "nullable"
        varchar rank "LexoRank, base 62"
        timestamptz created_at
        timestamptz updated_at
    }
    SPRINTS {
        uuid id PK
        uuid project_id FK
        varchar name "100"
        text goal "nullable"
        sprint_state state "planned | active | completed"
        date start_date "nullable"
        date end_date "nullable"
        timestamptz created_at
    }
    ISSUE_LINKS {
        uuid id PK
        uuid issue_a_id FK "smaller UUID"
        uuid issue_b_id FK "larger UUID"
        uuid created_by "Auth user id"
        timestamptz created_at
    }
    OUTBOX {
        uuid id PK
        uuid event_id UK
        varchar type "issue.created | issue.updated | issue.deleted"
        jsonb payload
        timestamptz created_at
        timestamptz published_at "nullable"
    }
    PROJECTS ||--o{ ISSUES : contains
    PROJECTS ||--o{ SPRINTS : has
    SPRINTS |o--o{ ISSUES : "plans"
    ISSUES |o--o{ ISSUES : "parent of (subtasks)"
    ISSUES ||--o{ ISSUE_LINKS : "side A"
    ISSUES ||--o{ ISSUE_LINKS : "side B"
```

Constraints the diagram can't show:
- `UNIQUE (project_id, number)` on issues.
- A subtask's parent must have no parent itself (one level).
- `CHECK (issue_a_id < issue_b_id)` and `UNIQUE (issue_a_id, issue_b_id)` on issue_links.
- `CHECK (story_points >= 0)` and `CHECK (start_date <= due_date)` on issues.
- A partial unique index allows only one `active` sprint per project.

## 4 `activity_db`
```mermaid
erDiagram
    TIMELINE_ENTRIES {
        uuid id PK
        uuid issue_id "Issue service id, no FK"
        varchar type "comment | worklog | created | status_changed | ..."
        uuid actor_id "Auth user id"
        text body "nullable: comment markdown or worklog note"
        jsonb data "structured data only"
        varchar event_id UK "nullable, event_id:index"
        timestamptz created_at "event occurred_at for history"
        timestamptz edited_at "nullable"
        timestamptz deleted_at "nullable, soft delete"
    }
```

Indexes: `(issue_id, created_at, id)` for paging, and a partial unique index on `(issue_id) WHERE type = 'created'`.

## 5 `notify_db`
```mermaid
erDiagram
    RECIPIENTS {
        uuid user_id PK "copy of Auth user id"
        varchar username "64"
        varchar email "254, nullable"
        varchar display_name "100, nullable"
        varchar status "active | disabled | deleted"
        timestamptz updated_at
    }
    WATCHERS {
        uuid issue_id PK "Issue service id"
        uuid user_id PK "recipient"
        timestamptz created_at
    }
    NOTIFICATIONS {
        uuid id PK
        uuid recipient_id "recipient user id"
        varchar type "assigned | status_changed | comment | mention"
        uuid issue_id "Issue service id"
        varchar issue_key "20"
        uuid actor_id "Auth user id"
        jsonb data
        timestamptz created_at
        timestamptz read_at "nullable"
        timestamptz email_sent_at "nullable"
    }
    PROCESSED_EVENTS {
        uuid event_id PK
        timestamptz processed_at
    }
    RECIPIENTS ||..o{ WATCHERS : watches
    RECIPIENTS ||..o{ NOTIFICATIONS : receives
```

`recipients` is filled from `user.*` events, so a watcher or notification can briefly refer to a user whose recipient row hasn't arrived yet. For that reason these references are not foreign keys.
