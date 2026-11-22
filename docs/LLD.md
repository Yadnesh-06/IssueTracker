# Low-Level Design (LLD)
## Issue Tracker — Jira-Style Project and Issue Management

Author: Yadnesh Sirdeshmukh · 13 Nov 2026 · Companion to: HLD.md

| Item | Decision |
|---|---|
| Services | Auth, Issue, Activity, Notification (FastAPI) |
| Data | PostgreSQL 17, one logical database and user per service |
| Messaging | RabbitMQ topic exchange `tracker.events`, transactional outbox |
| Frontend | React + TypeScript (Vite) single-page app |
| Delivery | Docker Compose locally (Phases 0–6); AWS ECS Fargate (Phase 7) |

Where the project brief does not fix a detail, this document states an assumption, marked **Assumption**.

---

## 1. Introduction

### 1.1 Purpose
This document turns the HLD into a buildable design: database schemas, API contracts, event payloads, queue configuration, algorithms, frontend structure, configuration and deployment steps. It is the reference for implementing Phases 0–7.

### 1.2 Scope
It covers all four backend services, the shared library, the gateway, the SPA, CI/CD and the AWS deployment. Out-of-scope features are those listed in HLD section 1.

### 1.3 Technology stack

| Layer | Technology |
|---|---|
| Language / runtime | Python 3.11 |
| Web framework | FastAPI, Pydantic v2, pydantic-settings, uvicorn |
| Persistence | SQLAlchemy 2.0 (sync, psycopg 3), Alembic (one history per service), PostgreSQL 17 with `pg_trgm` |
| Security | PyJWT (RS256), argon2-cffi |
| Messaging | RabbitMQ (management plugin), aio-pika |
| Internal HTTP client | httpx |
| Frontend | React, TypeScript, Vite, React Router, TanStack React Query, react-markdown (raw HTML off), dnd-kit, Tailwind CSS |
| Testing | pytest (real Postgres), Playwright (E2E) |
| Quality | ruff, ruff-format, mypy, pre-commit |
| Local runtime | Docker Compose, Nginx gateway |
| Cloud | AWS ECS Fargate, ALB, ECR, RDS, S3 + CloudFront, SES, Amazon MQ or hosted RabbitMQ, SSM / Secrets Manager, Terraform |
| CI/CD | GitLab CI |

Exact versions are pinned in each `requirements.txt` and `package.json`.

### 1.4 Conventions

| Topic | Rule |
|---|---|
| JSON | snake_case field names; UTC ISO-8601 timestamps (`2026-11-13T14:00:00Z`); dates as `YYYY-MM-DD` |
| IDs | UUID v4 for every primary key; issue keys (`SCRUM-12`) are a separate unique column |
| Errors | `{"code": "...", "message": "...", "details": {...}}` (section 10) |
| List pagination | `limit` (default 20, max 100) and `offset`; response `{items, total, limit, offset}` |
| Timeline pagination | cursor = base64 of `created_at|id`; response `{items, next_cursor}` |
| Auth header | `Authorization: Bearer <access token>` |
| Internal header | `X-Service-Token: <INTERNAL_SERVICE_TOKEN>` on `/internal/*` only |
| Tracing | `X-Request-ID` on every request and log line |
| Docs | Each service serves OpenAPI at `/docs` and `/openapi.json` |

---

## 2. Repository and Code Structure

### 2.1 Monorepo layout

```text
issue-tracker/
├── services/
│   ├── auth/
│   ├── issue/
│   ├── activity/
│   └── notification/
├── libs/common/                 # tiny shared package (pip install ./libs/common)
├── contracts/                   # JSON Schemas for every event
├── frontend/                    # React + TS SPA
├── e2e/                         # Playwright tests
├── infra/
│   ├── docker-compose.yml
│   ├── nginx.conf
│   ├── init-db.sql
│   ├── rabbitmq/definitions.json
│   ├── scripts/                 # gen-keys.sh, migrate.sh, deploy.sh
│   └── terraform/               # added in Phase 7
├── .gitlab-ci.yml
├── .pre-commit-config.yaml
├── .editorconfig
├── .gitignore
└── README.md
```

### 2.2 Service layout (same for all four services)

```text
services/<name>/
├── app/
│   ├── main.py            # create_app(): middleware, error handlers, routers
│   ├── config.py          # Settings (pydantic-settings)
│   ├── db.py              # engine, SessionLocal, get_session dependency
│   ├── models/            # SQLAlchemy ORM models
│   ├── schemas/           # Pydantic request/response models
│   ├── api/               # FastAPI routers (public and internal)
│   ├── services/          # business logic, one module per aggregate
│   ├── repositories/      # SQL queries
│   ├── clients/           # sync HTTP clients to other services (Issue, Activity)
│   ├── handlers/          # event handlers (Activity, Notification)
│   ├── worker.py          # python -m app.worker  (relay or consumer)
│   ├── backfill.py        # Auth and Issue only
│   └── seed.py            # demo data
├── alembic/  + alembic.ini
├── tests/                 # conftest.py uses a real Postgres test database
├── Dockerfile
└── requirements.txt
```

**Layering rule:** routers validate input and call a service function; services hold business rules and own the transaction; repositories hold SQL. Routers never run SQL, and repositories never commit.

**Transaction rule:** one request = one transaction. The service function opens it, writes the change and any outbox row, and commits once.

### 2.3 `libs/common` (kept small)

| Module | Contents |
|---|---|
| `auth.py` | `get_current_user` dependency: reads `JWT_PUBLIC_KEY`, verifies RS256 signature, `exp` and `type == "access"`, returns `CurrentUser(id: UUID, username: str)` |
| `internal.py` | `require_service_token` dependency: compares `X-Service-Token` with `INTERNAL_SERVICE_TOKEN` (constant-time compare) |
| `events.py` | `EventEnvelope` Pydantic model and `build_event(type, payload, version=1, request_id=None)` |
| `outbox.py` | `OutboxBase` model mixin, `add_outbox_event(session, event)`, `run_relay(session_factory, publisher)` loop |
| `publisher.py` | `Publisher` protocol plus `RabbitPublisher` (aio-pika, publisher confirms) and `FakePublisher` for tests |
| `logging.py` | JSON log formatter, `RequestIDMiddleware`, `request_id_ctx` context variable |
| `errors.py` | `AppError(code, message, status, details)` and handlers for `AppError`, `RequestValidationError`, `HTTPException` and unexpected exceptions |

### 2.4 Docker image
One Dockerfile per service, built from the repo root so it can install `libs/common`:
- Base image `python:3.11-slim`; runs as a non-root user `app`.
- `pip install ./libs/common -r services/<name>/requirements.txt`.
- Default command: `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Worker command: `python -m app.worker`.
- Migrations: `alembic upgrade head`, run as a one-off task, never at container start.

---

## 3. Per-Service Design

### 3.1 Auth Service

#### 3.1.1 Database schema (`auth_db`)

```text
users                                   outbox
──────────────────────────────          ──────────────────────────────
id            uuid  PK                  id            uuid  PK
username      varchar(64) UNIQUE        event_id      uuid  UNIQUE
email         varchar(254) UNIQUE NULL  type          varchar(64)
display_name  varchar(100) NULL         payload       jsonb   (full envelope)
password_hash varchar(255)              created_at    timestamptz
status        user_status               published_at  timestamptz NULL
created_at    timestamptz
updated_at    timestamptz
deleted_at    timestamptz NULL
```

| Object | Definition |
|---|---|
| Enum `user_status` | `active`, `disabled`, `deleted` |
| Index | `ix_users_username_lower` on `lower(username)` (case-insensitive login and search) |
| Index | `ix_users_display_name_trgm` GIN `gin_trgm_ops` on `display_name` (autocomplete) |
| Index | `ix_outbox_unpublished` on `(created_at)` WHERE `published_at IS NULL` |

- Emails are stored lowercased. A deleted user's email is NULL; PostgreSQL allows many NULLs under a unique constraint.
- `username` is `varchar(64)` because the tombstone `deleted-<uuid>` is 44 characters; the API still accepts only 3–30 characters.
- **Assumption:** usernames are unique case-insensitively (enforced by a unique index on `lower(username)`).

#### 3.1.2 Public API

| Method & path | Auth | Request | Success | Errors |
|---|---|---|---|---|
| `POST /api/auth/register` | none | `{username, email, password, display_name?}` | 201 `User` | 409 `USERNAME_TAKEN` / `EMAIL_TAKEN`, 422 |
| `POST /api/auth/login` | none | `{username_or_email, password}` | 200 `{access, refresh}` | 401 `INVALID_CREDENTIALS` |
| `POST /api/auth/refresh` | none | `{refresh}` | 200 `{access, refresh}` | 401 `INVALID_TOKEN` |
| `GET /api/auth/me` | access | — | 200 `User` | 401 |
| `PATCH /api/users/me` | access | `{display_name}` | 200 `User` | 422 |
| `DELETE /api/users/me` | access | — | 204 | 401 |
| `GET /api/users?q=&status=active&limit=` | access | query | 200 `{items: User[]}` | 422 |
| `GET /api/users/batch?ids=a,b,c` | access | up to 100 ids | 200 `UserSummary[]` | 422 if > 100 or invalid UUID |

```json
User        = {"id": "uuid", "username": "yadnesh", "email": "y@example.com",
               "display_name": "Yadnesh", "status": "active", "created_at": "..."}
UserSummary = {"id": "uuid", "username": "yadnesh", "display_name": "Yadnesh", "status": "active"}
            | {"id": "uuid", "display_name": "Deleted user", "status": "deleted"}   // no username
```

**Validation**
- `username`: `^[A-Za-z0-9_]{3,30}$`.
- `email`: valid address (Pydantic `EmailStr`), lowercased.
- `password`: at least 8 characters. **Assumption:** at most 128.
- `display_name`: 1–100 characters, trimmed.

**Behaviour**
- Login finds the user by `lower(username)` or by email. A wrong password, an unknown user and a non-active user all return the same 401, so the API doesn't reveal which accounts exist.
- `GET /api/users` matches `q` against the start of `username` or anywhere in `display_name` (`ILIKE`), returns active users only unless `status` is given, and orders results by username. `limit` defaults to 10, max 100.
- Batch lookup ignores unknown IDs and returns the users in the order requested. Disabled and deleted users come back as `"Deleted user"` with no `username`.

#### 3.1.3 Internal API (service token)

| Method & path | Response | Used by |
|---|---|---|
| `GET /internal/users/{id}` | 200 `{id, status}`; 404 if unknown | Issue (assignee check) |
| `POST /internal/users/{id}/disable` | 200 `{id, status: "disabled"}`; emits `user.updated` | admin script |

#### 3.1.4 Soft delete (`DELETE /api/users/me`)
In one transaction:
1. Set `status = deleted`, `deleted_at = now()`, `email = NULL`, `display_name = NULL`.
2. Set `username = 'deleted-' || id`.
3. Write outbox row `user.deleted {user_id}`.

Existing tokens stay valid until they expire (at most 15 minutes), but refresh fails immediately.

#### 3.1.5 Events written to the outbox

| Trigger | Event |
|---|---|
| Register | `user.registered {user_id, username, email, display_name}` |
| Update display name, disable | `user.updated {user_id, username, display_name, status}` |
| Delete | `user.deleted {user_id}` |

#### 3.1.6 Workers and scripts
- `python -m app.worker`: outbox relay (section 5.4).
- `python -m app.backfill`: writes `user.registered` for every active or disabled user, followed by `user.updated` when the user is disabled, and `user.deleted` for every deleted user. Run once per environment after workers are up.
- `python -m app.seed`: creates the demo user `demo` / `Demo@12345` (documented in the README).

---

### 3.2 Issue Service

#### 3.2.1 Database schema (`issue_db`)

```text
projects 1 ────< issues >──── 0..1 sprints >──── 1 projects
                   │  ^
                   │  └── parent_id (self, one level)
                   │
                   └──< issue_links >── (issue_a_id, issue_b_id)
```

**projects**

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| key | varchar(10) UNIQUE | `^[A-Z]{2,10}$` |
| name | varchar(100) | |
| issue_counter | integer NOT NULL default 0 | incremented atomically |
| created_by | uuid | Auth user ID |
| created_at | timestamptz | |

**issues**

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| project_id | uuid FK → projects | |
| number | integer | per-project sequence |
| key | varchar(20) UNIQUE | `<project key>-<number>` |
| type | `issue_type` | `task`, `story`, `bug` |
| title | varchar(200) | 1–200 characters |
| description | text NULL | up to 10,000 characters, markdown |
| status | `issue_status` | `todo`, `in_progress`, `in_review`, `done` |
| priority | `issue_priority` | `none`, `low`, `medium`, `high` (default `none`) |
| reporter_id | uuid | from the JWT |
| assignee_id | uuid NULL | validated against Auth |
| parent_id | uuid NULL FK → issues | immutable after creation |
| sprint_id | uuid NULL FK → sprints | |
| labels | text[] NOT NULL default `'{}'` | normalised, at most 10 |
| story_points | numeric(5,1) NULL | CHECK `>= 0` |
| start_date | date NULL | |
| due_date | date NULL | CHECK `start_date <= due_date` when both are set |
| rank | varchar(64) | LexoRank-style, base 62 |
| created_at, updated_at | timestamptz | |

Constraints and indexes on `issues`:
- `UNIQUE (project_id, number)`.
- `ix_issues_project_status (project_id, status)`, `ix_issues_assignee (assignee_id)`, `ix_issues_parent (parent_id)`, `ix_issues_sprint (sprint_id)`.
- `ix_issues_project_rank (project_id, rank)` for backlog and board ordering.
- `ix_issues_title_trgm` GIN `gin_trgm_ops` on `title` (case-insensitive search).
- `ix_issues_labels` GIN on `labels`.

**sprints**

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| project_id | uuid FK → projects | |
| name | varchar(100) | |
| goal | text NULL | |
| state | `sprint_state` | `planned`, `active`, `completed` |
| start_date, end_date | date NULL | |
| created_at | timestamptz | |

Partial unique index `ux_sprints_one_active (project_id) WHERE state = 'active'` makes the database itself enforce one active sprint per project.

**issue_links**

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| issue_a_id | uuid FK → issues ON DELETE CASCADE | the smaller UUID |
| issue_b_id | uuid FK → issues ON DELETE CASCADE | the larger UUID |
| created_by | uuid | |
| created_at | timestamptz | |

`CHECK (issue_a_id < issue_b_id)`, `UNIQUE (issue_a_id, issue_b_id)`, and an index on `issue_b_id` for reverse lookups.

**outbox**: same structure as Auth's (shared model in `libs/common`).

#### 3.2.2 Public API — projects

| Method & path | Request | Success | Errors |
|---|---|---|---|
| `POST /api/projects` | `{key, name}` | 201 `Project` | 409 `PROJECT_KEY_TAKEN`, 422 |
| `GET /api/projects` | `limit, offset` | 200 page of `Project` | |
| `GET /api/projects/{id}` | — | 200 `Project` | 404 |
| `GET /api/projects/{id}/labels?q=` | — | 200 `{items: string[]}` (max 20, prefix match) | 404 |

#### 3.2.3 Public API — issues

| Method & path | Request | Success | Errors |
|---|---|---|---|
| `POST /api/issues` | `IssueCreate` | 201 `IssueDetail` | 404 project/parent, 422, 503 |
| `GET /api/issues` | filters (below) | 200 page of `IssueListItem` | 422 |
| `GET /api/issues/{id}` | — | 200 `IssueDetail` | 404 |
| `PUT /api/issues/{id}` | full editable fields | 200 `IssueDetail` | 404, 422, 503 |
| `PATCH /api/issues/{id}` | any editable field | 200 `IssueDetail` | 404, 422, 503 |
| `DELETE /api/issues/{id}` | — | 204 | 403 `NOT_REPORTER`, 409 `HAS_SUBTASKS` |
| `PATCH /api/issues/{id}/rank` | `{before_id?, after_id?}` | 200 `{id, rank}` | 404, 422 |
| `GET /api/issues/{id}/links` | — | 200 `LinkedIssue[]` | 404 |
| `POST /api/issues/{id}/links` | `{target_issue_id}` | 201 `LinkedIssue` | 404, 409 `LINK_EXISTS`, 422 `SELF_LINK` |
| `DELETE /api/issues/{id}/links/{other_id}` | — | 204 | 404 |

`IssueCreate`: `{project_id, type, title, description?, priority?, assignee_id?, parent_id?, sprint_id?, labels?, story_points?, start_date?, due_date?}`.

Editable fields (PUT/PATCH): `type, title, description, status, priority, assignee_id, sprint_id, labels, story_points, start_date, due_date`. `parent_id` and `project_id` in an edit request return 422 `IMMUTABLE_FIELD`.

**List filters** (`GET /api/issues`), combined with AND:

| Param | Meaning |
|---|---|
| `project` | project ID |
| `status`, `priority`, `type` | enum value; repeatable (`status=todo&status=done`) |
| `assignee` | user ID, or `none` for unassigned |
| `label` | issues whose labels contain this value |
| `sprint` | `none` (backlog), `active` (the active sprint of `project`) or a sprint ID |
| `parent` | parent ID (lists subtasks) |
| `q` | case-insensitive title match: `title ILIKE '%' || q || '%'` (uses the trigram index) |
| `order` | `rank` (default when `sprint` is set) or `-created_at` (default otherwise) |
| `limit`, `offset` | pagination |

`IssueListItem`: `{id, key, type, title, status, priority, assignee_id, reporter_id, parent_id, parent_key, sprint_id, labels, story_points, due_date, rank, updated_at}`.

`IssueDetail`: everything in `IssueListItem` plus `{project_id, description, start_date, created_at, subtasks: [{id, key, title, status, assignee_id, type}]}`.

`LinkedIssue`: `{issue_id, key, title, status, type, link_type: "relates_to"}`.

#### 3.2.4 Public API — sprints

| Method & path | Request | Success | Errors |
|---|---|---|---|
| `POST /api/sprints` | `{project_id, name, goal?, start_date?, end_date?}` | 201 `Sprint` | 404, 422 |
| `GET /api/sprints?project=&state=` | query | 200 `{items: Sprint[]}` | |
| `PATCH /api/sprints/{id}` | `{name?, goal?, start_date?, end_date?}` | 200 `Sprint` | 404, 409 if completed |
| `POST /api/sprints/{id}/start` | — | 200 `Sprint` | 409 `ACTIVE_SPRINT_EXISTS`, 409 if not planned |
| `POST /api/sprints/{id}/complete` | — | 200 `{sprint, moved_issue_ids}` | 409 if not active |

#### 3.2.5 Internal API

`GET /internal/issues/{id}` → `{id, key, title, project_id, reporter_id, assignee_id}`; 404 if the issue does not exist.

#### 3.2.6 Business rules and algorithms

**Issue key generation** (inside the create transaction):
```sql
UPDATE projects SET issue_counter = issue_counter + 1
WHERE id = :project_id
RETURNING key, issue_counter;
```
The row lock serialises concurrent creates in the same project, so two parallel requests always get consecutive numbers. The issue is inserted with `number = issue_counter` and `key = key || '-' || issue_counter`.

**Rank (`rank_between(a, b)`)**, a pure function in `app/services/rank.py`:
- Alphabet `0-9A-Za-z` (base 62). `a = None` means "before everything"; `b = None` means "after everything".
- Returns the shortest string `m` with `a < m < b`, found by walking digit by digit and taking the midpoint; when two neighbours are adjacent, it appends a digit.
- New issue: `rank_between(last_rank_in_project, None)`.
- Move: `PATCH /rank {before_id, after_id}` loads both neighbours' ranks and stores `rank_between(after.rank, before.rank)`. Here `after_id` is the issue the card is dropped below and `before_id` the issue it is dropped above.
- **Rebalance**: if the result would exceed 64 characters, every issue in the project is re-ranked with evenly spaced keys in one transaction. Rank changes write no outbox event and no history.

**Subtasks**
- Creating with `parent_id`: the parent must exist and be in the same project (**Assumption**). The parent must have no parent itself (422 `NESTING_NOT_ALLOWED`). `type` defaults to `task`, and `sprint_id` is copied from the parent.
- Deleting an issue that has subtasks returns 409 `HAS_SUBTASKS`.
- `parent_key` is filled in by a self-join in list and detail queries.

**Links**
- Normalise the pair as `(min(id, target), max(id, target))`. A self-link returns 422; a duplicate returns 409.
- On add or remove, write `issue.updated` for **both** issues with `{field: "links", from: [keys before], to: [keys after]}`.

**Labels**: trim, lowercase, remove duplicates; at most 10, each 1–30 characters, otherwise 422. The autocomplete query is:
```sql
SELECT DISTINCT l FROM issues, unnest(labels) AS l
WHERE project_id = :p AND l LIKE :q || '%' ORDER BY l LIMIT 20;
```

**Sprints**
- Start: allowed only from `planned`. The partial unique index turns a second active sprint into 409.
- Complete: in one transaction, set the state to `completed`, set `sprint_id = NULL` on every issue in the sprint whose status is not `done`, and write one `issue.updated` (`sprint_id` from → `null`) per moved issue.
- Assigning an issue to a sprint: the sprint must be in the same project and not `completed`.

**Assignee validation**
- `AuthClient.get_user_status(id)` calls `GET /internal/users/{id}` with a 2-second timeout.
- Results are cached in-process for 60 seconds (`cachetools.TTLCache`, max 1,000 entries).
- Unknown user or status not `active` → 422 `INVALID_ASSIGNEE`. Timeout or connection error → 503 `DEPENDENCY_UNAVAILABLE`, and nothing is written.

**Permissions**: any authenticated user can create or edit. `DELETE /api/issues/{id}` requires `reporter_id == current_user.id`, otherwise 403.

**Change detection for `issue.updated`**: the service compares old and new values for each editable field and builds `changes = [{field, from, to}]` from the fields that differ. Values are serialised as JSON (UUIDs as strings, dates as ISO strings, labels as sorted lists). If `changes` is empty, no outbox row is written and `updated_at` is unchanged.

#### 3.2.7 Events written to the outbox

| Trigger | Event |
|---|---|
| Create | `issue.created` |
| Edit (fields changed), sprint completion, link add/remove | `issue.updated` |
| Delete | `issue.deleted` |

#### 3.2.8 Workers and scripts
- `python -m app.worker`: outbox relay.
- `python -m app.backfill`: writes one `issue.created` per issue, in `created_at` order.
- `python -m app.seed`: the demo project, sprint, issues and subtasks (Phase 6).

---

### 3.3 Activity Service

#### 3.3.1 Database schema (`activity_db`)

**timeline_entries**

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| issue_id | uuid | Issue service ID (no FK) |
| type | varchar(32) | see the entry types below |
| actor_id | uuid | user who acted |
| body | text NULL | comment markdown, or work log note |
| data | jsonb NOT NULL default `{}` | structured data only, never rendered text |
| event_id | varchar(80) UNIQUE NULL | `"<event_id>:<index>"` for event-made entries |
| created_at | timestamptz | the event's `occurred_at` for system entries; `now()` for comments and work logs |
| edited_at | timestamptz NULL | |
| deleted_at | timestamptz NULL | soft delete for comments and work logs |

Indexes:
- `ix_timeline_issue_created (issue_id, created_at, id)` for timeline paging.
- `ux_timeline_one_created (issue_id) WHERE type = 'created'` (at most one "created" entry per issue).
- `ix_timeline_actor (issue_id, actor_id)` for participants.

**Entry types and their `data`**

| type | Source | `data` |
|---|---|---|
| `comment` | API | `{mentioned_user_ids: [uuid]}` |
| `worklog` | API | `{minutes: int, date: "YYYY-MM-DD"}` |
| `created` | `issue.created` | `{key, type, title, parent_id, parent_key?}` |
| `status_changed` | `issue.updated` | `{from, to}` |
| `assigned` / `unassigned` | `issue.updated` (`assignee_id`) | `{from, to}` |
| `priority_changed` | `issue.updated` | `{from, to}` |
| `sprint_changed` | `issue.updated` | `{from, to}` (sprint IDs) |
| `labels_changed` | `issue.updated` | `{from: [], to: []}` |
| `story_points_changed` | `issue.updated` | `{from, to}` |
| `due_date_changed` / `start_date_changed` | `issue.updated` | `{from, to}` |
| `link_added` / `link_removed` | `issue.updated` (`links`) | `{keys: [added or removed keys]}` |
| `field_changed` | any other field (title, type, description) | `{field, from, to}`; for `description` only `{field}` |

#### 3.3.2 Public API

| Method & path | Request | Success | Errors |
|---|---|---|---|
| `GET /api/issues/{id}/activity` | `filter=all\|comments\|history\|worklog`, `order=asc\|desc` (default `asc`), `limit` (default 20, max 100), `cursor` | 200 `{items, next_cursor, worklog_total_minutes?}` | 422 bad cursor |
| `POST /api/issues/{id}/comments` | `{body}` (1–10,000 characters) | 201 `Entry` | 404 issue, 503 |
| `PATCH /api/comments/{id}` | `{body}` | 200 `Entry` (sets `edited_at`) | 403 `NOT_AUTHOR`, 404 |
| `DELETE /api/comments/{id}` | — | 204 (soft delete) | 403, 404 |
| `GET /api/issues/{id}/participants` | — | 200 `{user_ids: [uuid]}` | 404, 503 |
| `POST /api/issues/{id}/worklogs` | `{minutes > 0, date, note?}` | 201 `Entry` | 404, 422, 503 |
| `PATCH /api/worklogs/{id}` | `{minutes?, date?, note?}` | 200 `Entry` | 403, 404 |
| `DELETE /api/worklogs/{id}` | — | 204 (soft delete) | 403, 404 |

`Entry`: `{id, issue_id, type, actor_id, body, data, created_at, edited_at}`.

- **Filters:** `comments` → `type = 'comment'`; `worklog` → `type = 'worklog'`, and the response adds `worklog_total_minutes` (the sum over non-deleted work logs); `history` → every other type; `all` → everything. Soft-deleted rows are always excluded.
- **Cursor:** base64url of `"<created_at ISO>|<id>"`. The next page is fetched with `(created_at, id) > (:c, :i)` for `asc`, or `<` for `desc`, ordered by `created_at, id`.
- **Participants:** distinct `actor_id` values from the timeline, plus the reporter and assignee from the internal issue call.

#### 3.3.3 Comment creation
1. Call `IssueClient.get_issue(issue_id)` (`GET /internal/issues/{id}`, 2-second timeout). A 404 from Issue becomes 404 `ISSUE_NOT_FOUND`; a timeout or error becomes 503.
2. Extract mentions with the regex `@\[([0-9a-fA-F-]{36})\]` and remove duplicates.
3. Insert the `comment` entry with `data.mentioned_user_ids`, and commit.
4. After commit, publish `comment.added` directly to `tracker.events` (best effort; failures are logged with the request ID, and the API still returns 201).

Only the author (`actor_id == current_user.id`) can edit or delete a comment or work log.

#### 3.3.4 Worker (`python -m app.worker`)
Consumes `activity.issue-events` (section 5).

| Event | Action |
|---|---|
| `issue.created` | Insert a `created` entry with `event_id = "<event_id>:0"` and `created_at = occurred_at`. If a `created` entry already exists for the issue, do nothing (`ON CONFLICT DO NOTHING`). |
| `issue.updated` | For each item `i` in `changes`, map the field to an entry type (table in 3.3.1) and insert it with `event_id = "<event_id>:<i>"`. Duplicates are skipped by the unique `event_id`. |
| `issue.deleted` | Delete every entry for `issue_id`. |
| unknown type | Ack and log at WARNING level (forward compatibility). |

Each message is handled in one transaction and acked only after commit.

---

### 3.4 Notification Service

#### 3.4.1 Database schema (`notify_db`)

```text
recipients                      watchers                     notifications
────────────────────────        ───────────────────────      ─────────────────────────────
user_id      uuid PK            issue_id   uuid  PK(1)       id            uuid PK
username     varchar(64)        user_id    uuid  PK(2)       recipient_id  uuid
email        varchar(254) NULL  created_at timestamptz       type          varchar(32)
display_name varchar(100) NULL                               issue_id      uuid
status       varchar(16)                                     issue_key     varchar(20)
updated_at   timestamptz        processed_events             actor_id      uuid
                                ───────────────────────      data          jsonb
                                event_id     uuid PK         created_at    timestamptz
                                processed_at timestamptz     read_at       timestamptz NULL
                                                             email_sent_at timestamptz NULL
```

Indexes: `ix_notifications_recipient (recipient_id, created_at DESC, id)`; partial `ix_notifications_unread (recipient_id) WHERE read_at IS NULL`; `ix_watchers_user (user_id)`.

Notification types: `assigned`, `status_changed`, `comment`, `mention`.

#### 3.4.2 Public API

| Method & path | Request | Success |
|---|---|---|
| `GET /api/issues/{id}/watchers` | — | 200 `{watcher_ids: [uuid], watching: bool}` |
| `POST /api/issues/{id}/watchers` | — | 204 (watch yourself; idempotent) |
| `DELETE /api/issues/{id}/watchers` | — | 204 (unwatch yourself; idempotent) |
| `GET /api/notifications?unread=&limit=&cursor=` | query | 200 `{items, next_cursor, unread_count}` |
| `POST /api/notifications/{id}/read` | — | 204 (404 if not the caller's) |
| `POST /api/notifications/read-all` | — | 204 |

Watch and unwatch validate issue access. The notification worker currently ignores `issue.deleted`: watcher and notification rows remain stored, although notification APIs filter out inaccessible issues. Follow-up: decide the retention and cleanup policy for these rows.

#### 3.4.3 Worker (`python -m app.worker`)
Consumes `notification.events`. Each message runs in one transaction: first `INSERT INTO processed_events ... ON CONFLICT DO NOTHING`. If the event was already processed, the handler skips it and acks. Otherwise it applies the handler and commits.

| Event | Action |
|---|---|
| `user.registered` / `user.updated` | Upsert the `recipients` row. |
| `user.deleted` | Set `status = deleted`, `email = NULL`, `display_name = NULL`. |
| `issue.created` | Add the reporter and the assignee (if any) as watchers (`ON CONFLICT DO NOTHING`). |
| `issue.updated` | If `assignee_id` changed to a user: add them as a watcher and notify them (`assigned`). If `status` changed: notify all watchers (`status_changed`). |
| `issue.deleted` | Ignored; existing watcher and notification rows remain stored. |
| `comment.added` | Notify watchers (`comment`) and mentioned users (`mention`). |

**Fan-out rules**, in `build_recipients(event) -> dict[user_id, type]`:
1. Collect the candidates for each type.
2. When a user qualifies for both `mention` and another type, keep one notification of type `mention`.
3. Remove the actor (`actor_id`, or `author_id` for comments).
4. Remove users whose recipient row is missing, disabled or deleted.
5. Insert one `notifications` row per remaining user, then send the email.

#### 3.4.4 Email
```python
class EmailSender(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...
```
- `LogEmailSender` (default, local) writes the email to the JSON log. `SesEmailSender` (AWS) calls `boto3 ses.send_email` from `SES_FROM_ADDRESS`. The `EMAIL_SENDER` setting (`log` or `ses`) chooses between them.
- Plain-text body, for example: `"Yadnesh assigned SCRUM-12 to you: Fix login bug\n<APP_BASE_URL>/issues/<issue_id>"`.
- After a successful send, `email_sent_at` is set. A send failure raises, so the message is retried and then dead-lettered. **Assumption:** a recipient with no email gets an in-app notification only.

---

## 4. Event Contracts

### 4.1 Envelope

```json
{
  "event_id": "8f0c2c3e-5b1a-4d43-9a8e-0d6f5f2b7c11",
  "type": "issue.updated",
  "version": 1,
  "occurred_at": "2026-11-13T14:05:12.481Z",
  "payload": { },
  "meta": { "request_id": "c1d2e3f4..." }
}
```

- `event_id` is a UUID, unique per event and used for deduplication.
- `type` follows `domain.action` and is also the routing key.
- `occurred_at` is the commit-time timestamp from the producer.
- `meta.request_id` is added in Phase 6 (an additive change).

### 4.2 Payloads

| Event | Producer | Payload fields (all IDs are UUID strings) |
|---|---|---|
| `user.registered` v1 | Auth | `user_id, username, email, display_name` |
| `user.updated` v1 | Auth | `user_id, username, display_name, status` |
| `user.deleted` v1 | Auth | `user_id` |
| `issue.created` v1 | Issue | `issue_id, project_id, key, type, title, status, priority, reporter_id, assignee_id, parent_id, actor_id` |
| `issue.updated` v1 | Issue | `issue_id, project_id, key, actor_id, changes: [{field, from, to}]` |
| `issue.deleted` v1 | Issue | `issue_id, project_id, key, actor_id` |
| `comment.added` v1 | Activity | `issue_id, title, reporter_id, assignee_id, comment_id, author_id, mentioned_user_ids` |

`changes[].field` values: `type, title, description, status, priority, assignee_id, sprint_id, labels, story_points, start_date, due_date, links`. For `description`, `from` and `to` are `null`; only the fact that it changed is sent, to keep events small.

**Assumption:** `issue.created` also carries `parent_key` (null for top-level issues), so Activity can show the parent key on a subtask's "created" entry without calling Issue. Like every payload change, this is additive.

### 4.3 Schemas and versioning
- One JSON Schema (draft 2020-12) per event: `contracts/<type>.v<version>.json`, for example `contracts/issue.updated.v1.json`.
- Producers validate the envelope with the Pydantic model; contract tests validate sample events against the JSON Schemas in CI.
- Changes are **additive only**: new optional fields are allowed. Removing or renaming a field, or changing a type, means a new `version`, and both versions are published until every consumer has moved over.
- Consumers ignore unknown fields and unknown event types.

---

## 5. Messaging Configuration

### 5.1 Exchanges

| Name | Type | Durable | Purpose |
|---|---|---|---|
| `tracker.events` | topic | yes | all domain events, routing key = event type |
| `tracker.dlx` | direct | yes | dead letters, routing key = source queue name |

### 5.2 Queues and bindings

| Queue | Bound to `tracker.events` with | Arguments |
|---|---|---|
| `activity.issue-events` | `issue.*` | `x-dead-letter-exchange=tracker.dlx`, `x-dead-letter-routing-key=activity.issue-events` |
| `notification.events` | `user.*`, `issue.*`, `comment.added` | `x-dead-letter-exchange=tracker.dlx`, `x-dead-letter-routing-key=notification.events` |
| `activity.issue-events.dlq` | `tracker.dlx` with key `activity.issue-events` | none |
| `notification.events.dlq` | `tracker.dlx` with key `notification.events` | none |

All queues are durable and classic. Locally, `infra/rabbitmq/definitions.json` declares everything (plus vhost `/` and user `tracker`), loaded through `load_definitions` in `rabbitmq.conf`. Workers also declare the same topology on startup with **identical** arguments; a mismatch fails with `PRECONDITION_FAILED`, which surfaces config drift early.

### 5.3 Publishing
- Messages are persistent (`delivery_mode=2`), with `content_type=application/json`, `message_id=event_id`, `type=<event type>`, and the routing key set to the event type.
- Publisher confirms are on. A row is marked published only after the broker confirms it.

### 5.4 Outbox relay
```text
loop forever:
    BEGIN
      SELECT * FROM outbox WHERE published_at IS NULL
      ORDER BY created_at LIMIT 100 FOR UPDATE SKIP LOCKED
      for each row: publish(row.payload) and wait for the confirm
      UPDATE outbox SET published_at = now() WHERE id IN (...)
    COMMIT
    sleep 1 s if the batch was empty
```
- If a publish fails, the transaction rolls back and the rows are retried on the next loop: at-least-once delivery.
- `SKIP LOCKED` lets several relay replicas run without publishing the same row twice.
- Published rows older than 7 days are deleted by the relay once per hour. **Assumption.**

### 5.5 Consuming
- Manual ack, `prefetch_count = 10`.
- Handler flow: parse envelope → run handler in a DB transaction → commit → `ack`.
- **Retries:** in-process, 3 attempts with exponential backoff (1 s, 2 s, 4 s). After the last failure → `reject(requeue=False)`, and RabbitMQ moves the message to `tracker.dlx`, which routes it to the queue's DLQ.
- An envelope that can't be parsed is rejected straight to the DLQ (no retries).
- DLQ messages are inspected in the management UI and re-published manually after a fix.

### 5.6 Idempotency per consumer

| Consumer | Mechanism |
|---|---|
| Activity | unique `timeline_entries.event_id = "<event_id>:<index>"`; partial unique index on `created` entries; `ON CONFLICT DO NOTHING` |
| Notification | `processed_events(event_id)` row inserted in the same transaction as the effects; recipient and watcher upserts |

---

## 6. Authentication and Token Lifecycle

### 6.1 Tokens

| Claim | Access token | Refresh token |
|---|---|---|
| `sub` | user ID | user ID |
| `username` | username | username |
| `iat` | issued at | issued at |
| `exp` | `iat` + 15 min | `iat` + 7 days |
| `type` | `"access"` | `"refresh"` |

- Signed with RS256 using the 2048-bit RSA private key in `JWT_PRIVATE_KEY` (Auth only).
- Every service verifies with `JWT_PUBLIC_KEY`: signature, `exp` (30 s leeway), and `type == "access"`.
- Refresh tokens are stateless (no table). `/api/auth/refresh` checks `type == "refresh"`, loads the user and refuses anyone who is not `active`. Every refresh returns a **new pair** (rotation), but old refresh tokens stay valid until they expire. This trade-off is accepted because the design has no token table.

### 6.2 Keys
- Locally, `infra/scripts/gen-keys.sh` runs `openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048` and writes PEMs to `infra/keys/` (git-ignored). Compose passes them into containers as environment variables.
- On AWS, the PEMs are stored in Secrets Manager and injected into ECS task definitions as secrets. Only the Auth task gets the private key.
- **Rotation (assumption):** generate a new pair, deploy the public key to all services, then deploy the new private key to Auth. Every user signs in again within 7 days.

### 6.3 SPA token handling
- The access token is kept in memory (React state inside `AuthContext`). The refresh token is in `localStorage["it.refresh"]`; the README documents the XSS trade-off.
- **On app load:** if a refresh token exists, call `/api/auth/refresh` before rendering protected routes.
- **On 401:** a single shared refresh call. Concurrent 401s wait on the same promise, then retry the original request once. If the refresh fails → logout.
- **Logout:** clear memory and `localStorage`, reset the React Query cache, and redirect to `/login`.

### 6.4 Deleted and disabled users
- They can't log in or refresh.
- Other services keep their IDs. Names resolve through `/api/users/batch`, which returns "Deleted user" without a username.
- Mention autocomplete (`/api/users?q=`) lists active users only.
- Notification skips them as recipients.

---

## 7. Sequence Diagrams for Key Flows

### 7.1 Login and silent refresh
```text
SPA      -> Gateway -> Auth : POST /api/auth/login {username_or_email, password}
Auth                        : verify argon2 hash, status = active
Auth     -> SPA             : 200 {access (15 min), refresh (7 d)}
SPA                         : keep access in memory, refresh in localStorage
  ... 15 minutes later ...
SPA      -> Gateway -> Issue: GET /api/issues  (expired access)
Issue    -> SPA             : 401 UNAUTHORIZED
SPA      -> Gateway -> Auth : POST /api/auth/refresh {refresh}
Auth     -> SPA             : 200 {access, refresh}   (or 401 -> logout)
SPA      -> Gateway -> Issue: GET /api/issues  (retried once)
```

### 7.2 Create issue with an assignee
```text
SPA      -> Gateway -> Issue : POST /api/issues {project_id, type, title, assignee_id}
Issue    -> Auth             : GET /internal/users/{assignee_id}   (cached 60 s, 2 s timeout)
Auth     -> Issue            : 200 {status: active}    (else 422 / 503, nothing saved)
Issue    -> issue_db         : BEGIN
                               UPDATE projects ... RETURNING issue_counter   -> SCRUM-7
                               INSERT issue (rank after last issue)
                               INSERT outbox issue.created
                               COMMIT
Issue    -> SPA              : 201 IssueDetail
Relay    -> RabbitMQ         : publish issue.created
RabbitMQ -> Activity worker  : insert "created" entry
RabbitMQ -> Notif. worker    : add reporter and assignee as watchers
```

### 7.3 Drag a card to another column on the board
```text
SPA                          : optimistic update (card moves to "In Review" at position p)
SPA      -> Gateway -> Issue : PATCH /api/issues/{id} {status: in_review}
Issue                        : UPDATE + outbox issue.updated {changes: [status]}
Issue    -> SPA              : 200
SPA      -> Gateway -> Issue : PATCH /api/issues/{id}/rank {after_id, before_id}
Issue                        : rank_between(); UPDATE rank (no event)
Issue    -> SPA              : 200      (if either call fails: revert both in the UI;
                                         if rank fails, PATCH status back to the old value)
Relay    -> RabbitMQ         : issue.updated
Activity worker              : status_changed entry (created_at = occurred_at)
Notif. worker                : notify watchers except the actor
SPA                          : refetch timeline now and after 1.5 s
```

### 7.4 Comment with an @mention
```text
SPA      -> Gateway -> Activity : POST /api/issues/{id}/comments {body: "... @[uuid] ..."}
Activity -> Issue               : GET /internal/issues/{id}       (404 / 503 on failure)
Issue    -> Activity            : {key, title, reporter_id, assignee_id}
Activity -> activity_db         : INSERT comment {mentioned_user_ids}; COMMIT
Activity -> SPA                 : 201 Entry
Activity -> RabbitMQ            : publish comment.added  (best effort, after commit)
RabbitMQ -> Notif. worker       : recipients = watchers (comment) + mentioned (mention)
                                  mention wins over comment; drop the author;
                                  drop deleted/disabled users; insert rows; send email
```

### 7.5 Complete a sprint
```text
SPA      -> Gateway -> Issue : POST /api/sprints/{id}/complete
Issue    -> issue_db         : BEGIN
                               UPDATE sprints SET state = completed
                               UPDATE issues SET sprint_id = NULL
                                 WHERE sprint_id = :id AND status <> 'done' RETURNING id, key
                               INSERT outbox issue.updated (one per moved issue)
                               COMMIT
Issue    -> SPA              : 200 {sprint, moved_issue_ids}
Activity worker              : sprint_changed entry on each moved issue
```

---

## 8. Gateway Routing

### 8.1 Nginx (local)
Nginx checks regex locations in the order they appear, and a `^~` prefix match is chosen before any regex is checked. That gives the required first-match behaviour:

```nginx
map $http_x_request_id $req_id { default $http_x_request_id; "" $request_id; }

upstream auth_api         { server auth-api:8000; }
upstream issue_api        { server issue-api:8000; }
upstream activity_api     { server activity-api:8000; }
upstream notification_api { server notification-api:8000; }

server {
  listen 80;
  proxy_set_header X-Request-ID $req_id;
  add_header X-Request-ID $req_id always;

  location ^~ /internal/ { return 404; }                                   # never routed

  # 1. Activity
  location ~ ^/api/issues/[^/]+/(activity|comments|worklogs|participants)(/|$) { proxy_pass http://activity_api; }
  location ~ ^/api/(comments|worklogs)(/|$)                                    { proxy_pass http://activity_api; }
  # 2. Notification
  location ~ ^/api/issues/[^/]+/watchers(/|$)                                 { proxy_pass http://notification_api; }
  location ~ ^/api/notifications(/|$)                                      { proxy_pass http://notification_api; }
  # 3. Auth
  location ~ ^/api/(auth|users)(/|$)                                          { proxy_pass http://auth_api; }
  # 4. Issue
  location ~ ^/api/(projects|issues|sprints)(/|$)                             { proxy_pass http://issue_api; }

  location / { return 404; }
}
```

- **CORS:** the gateway answers `OPTIONS` preflights and adds `Access-Control-Allow-Origin: ${CORS_ALLOWED_ORIGIN}` (rendered from a template with `envsubst`), allowing methods `GET, POST, PUT, PATCH, DELETE` and headers `Authorization, Content-Type, X-Request-ID`.
- **Security headers (Phase 6):** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`.
- **Limits:** `client_max_body_size 1m`; `proxy_read_timeout 15s`.

### 8.2 ALB (Phase 7)
A listener rule allows at most 5 path values, and ALB wildcards (`*`) also match `/`.

| Priority | Path patterns | Action |
|---|---|---|
| 1 | `/internal/*` | fixed response 404 |
| 10 | `/api/issues/*/activity*`, `/api/issues/*/comments*`, `/api/issues/*/worklogs*`, `/api/issues/*/participants*`, `/api/comments/*` | forward to `activity-api` |
| 11 | `/api/worklogs/*` | forward to `activity-api` |
| 20 | `/api/issues/*/watchers*`, `/api/notifications*` | forward to `notification-api` |
| 30 | `/api/auth/*`, `/api/users*` | forward to `auth-api` |
| 40 | `/api/projects*`, `/api/issues*`, `/api/sprints*` | forward to `issue-api` |
| default | — | fixed response 404 |

Each target group health-checks `GET /health` on port 8000.

---

## 9. Frontend Design

### 9.1 Routes

| Path | Page | Access |
|---|---|---|
| `/login`, `/register` | Auth forms | public |
| `/` | redirects to `/projects` | protected |
| `/projects` | Project list and create dialog | protected |
| `/issues` | Issue list with filters (filters live in the URL query string) | protected |
| `/issues/:issueId` | Issue detail | protected |
| `/projects/:projectId/backlog` | Backlog and sprint panels | protected |
| `/projects/:projectId/board` | Board | protected |

Protected routes are wrapped in `<ProtectedRoute>`, which waits for the initial refresh and then redirects to `/login` if there's no session.

### 9.2 Source structure

```text
frontend/src/
├── api/            client.ts (fetch wrapper, base URL, 401 interceptor), auth.ts, users.ts,
│                   projects.ts, issues.ts, sprints.ts, activity.ts, notifications.ts, types.ts
├── auth/           AuthContext.tsx, ProtectedRoute.tsx
├── hooks/          useUsers.ts, useDebounce.ts
├── features/
│   ├── projects/   ProjectsPage, CreateProjectDialog
│   ├── issues/     IssueListPage, FilterBar, IssueTable, IssueForm, IssueDetailPage,
│   │               DetailsPanel, SubtasksPanel, LinksPanel, LabelInput
│   ├── backlog/    BacklogPage, SprintPanel
│   ├── board/      BoardPage, Column, Card, Swimlane, useBoardMove.ts
│   ├── activity/   ActivitySection, Timeline, describeEntry.ts, CommentBox,
│   │               MentionAutocomplete, WorklogForm, Participants
│   └── notifications/ WatchToggle, NotificationBell
├── components/     Button, Dialog, Select, UserPicker, UserAvatar, Toast, Spinner,
│                   EmptyState, ErrorBoundary, Markdown
├── App.tsx, main.tsx, router.tsx
```

### 9.3 API client
- `apiFetch(path, options)` prefixes `import.meta.env.VITE_API_BASE_URL`, adds `Authorization` and a generated `X-Request-ID`, and parses the `{code, message, details}` error into an `ApiError` class.
- **401 handling:** `refreshOnce()` keeps one shared in-flight promise. The request is retried once; if the refresh fails, `logout()` runs.

### 9.4 React Query keys and refresh rules

| Data | Query key | Invalidated by |
|---|---|---|
| Current user | `['me']` | profile update |
| Users by id | `['users', sortedIds]` | stale after 5 min |
| Projects | `['projects']` | create project |
| Issue list | `['issues', filters]` | any issue mutation |
| Issue detail | `['issue', id]` | edits, subtask add, link change |
| Board / backlog | `['issues', {project, sprint}]` | moves (with an optimistic update) |
| Sprints | `['sprints', projectId]` | create, start, complete |
| Timeline | `['activity', issueId, filter, order]` (infinite query) | any action on the issue: invalidate now **and again after 1,500 ms** |
| Watchers | `['watchers', issueId]` | watch toggle |
| Notifications | `['notifications']` | polled every 30 s; mark read |

### 9.5 `useUsers(ids)`
- Removes duplicates from `ids`, sorts them, and splits them into chunks of 100 for `/api/users/batch`. Results are cached per ID.
- Returns `{nameOf(id), usernameOf(id), isLoading}`.
- `nameOf` returns the `display_name` or the username, and falls back to `"Deleted user"` for IDs that are missing, disabled or deleted.

### 9.6 Board move (`useBoardMove`)
1. Save a snapshot of the board query data; apply the move optimistically.
2. If the column changed: `PATCH /api/issues/{id} {status}`.
3. If the card was dropped at a specific position: `PATCH /api/issues/{id}/rank {after_id, before_id}`, where the neighbours are the cards directly above and below the drop point.
4. On any failure: restore the snapshot. If the status call succeeded but rank failed, send `PATCH {status: oldStatus}`. Show an error toast.
5. On success, invalidate the board query and the timeline of the moved issue.

**Keyboard alternative (accessibility):** each card has a "Move to…" menu with a status selector and up and down buttons.

### 9.7 Timeline rendering
- `describeEntry(entry, nameOf)` returns display parts. For example `status_changed` gives *"{actor} changed status from To Do to In Progress"*, `assigned` gives *"{actor} assigned to {user}"*, and `link_added` gives *"{actor} linked SCRUM-4"*.
- Entries are sorted by `created_at`, then `id`, with the order toggle.
- **Comments:** markdown is rendered with `react-markdown` (no raw HTML). Before rendering, `@[uuid]` tokens are replaced with `@username`, or `@Deleted user` for removed accounts.
- **Mention autocomplete:** typing `@` opens a picker backed by `/api/users?q=` (active users only). Choosing a user inserts `@[id]` into the text, and the preview tab shows `@username`.

### 9.8 UX states
Every page has a loading state (spinner or skeleton), an empty state, an error boundary, and toasts for server validation errors (driven by `ApiError.code`). Forms show field errors from `details`.

---

## 10. Error Handling and Resilience

### 10.1 Error shape
```json
{ "code": "INVALID_ASSIGNEE", "message": "Assignee is not an active user.",
  "details": { "field": "assignee_id" } }
```
For request validation, `details` is `{"errors": [{"loc": [...], "msg": "...", "type": "..."}]}`.

### 10.2 Error catalogue

| HTTP | Code | Where |
|---|---|---|
| 400 | `BAD_REQUEST` | malformed JSON |
| 401 | `UNAUTHORIZED` | missing, invalid or expired access token |
| 401 | `INVALID_CREDENTIALS` | login |
| 401 | `INVALID_TOKEN` | refresh with a bad, expired or access-type token, or a non-active user |
| 403 | `FORBIDDEN_SERVICE` | `/internal/*` without a valid service token |
| 403 | `NOT_REPORTER` | issue delete by someone else |
| 403 | `NOT_AUTHOR` | comment or work log edit/delete by someone else |
| 404 | `NOT_FOUND` / `ISSUE_NOT_FOUND` | any missing resource |
| 409 | `USERNAME_TAKEN`, `EMAIL_TAKEN` | register |
| 409 | `PROJECT_KEY_TAKEN` | create project |
| 409 | `HAS_SUBTASKS` | delete a parent issue |
| 409 | `LINK_EXISTS` | duplicate link |
| 409 | `ACTIVE_SPRINT_EXISTS`, `INVALID_SPRINT_STATE` | sprint start, complete or edit |
| 422 | `VALIDATION_ERROR` | Pydantic or business validation |
| 422 | `INVALID_ASSIGNEE` | assignee unknown or not active |
| 422 | `IMMUTABLE_FIELD`, `NESTING_NOT_ALLOWED`, `SELF_LINK`, `INVALID_SPRINT` | Issue rules |
| 503 | `DEPENDENCY_UNAVAILABLE` | sync call timed out or failed |
| 500 | `INTERNAL_ERROR` | unexpected error; details are logged, not returned |

### 10.3 Resilience rules

| Situation | Behaviour |
|---|---|
| Auth down during an issue create or assignee change | 503; nothing written; the SPA shows a "try again" toast |
| Issue down during a comment or work log | 503; nothing written |
| RabbitMQ down | APIs keep working; the outbox accumulates rows and the relay drains them on reconnect. `comment.added` may be lost (logged), meaning a missed notification only |
| Consumer handler error | 3 retries with backoff, then DLQ; the queue keeps moving |
| Duplicate delivery | idempotent consumers (section 5.6) |
| Database down | `/health` returns 503; the ECS or compose healthcheck restarts the container |

The internal HTTP clients use httpx with `timeout=2.0` and no automatic retries (a user is waiting), and they forward `X-Request-ID`.

---

## 11. Configuration

### 11.1 Environment variables

| Variable | Services | Example | Notes |
|---|---|---|---|
| `SERVICE_NAME` | all | `issue` | added to every log line |
| `AUTH_DB_HOST` | all | AWS RDS endpoint | shared RDS instance hosting the four service databases |
| `AUTH_DB_PORT` | all | `5432` | PostgreSQL TLS is required |
| `DATABASE_URL` | all | `postgresql+psycopg://issue_user:***@<rds-endpoint>:5432/issue_db?sslmode=require` | each service has its own database and user |
| `RABBITMQ_URL` | all workers, Activity API | `amqp://tracker:***@rabbitmq:5672/` | |
| `JWT_PUBLIC_KEY` | all | PEM | verification |
| `JWT_PRIVATE_KEY` | Auth | PEM | signing; Auth only |
| `ACCESS_TOKEN_TTL_MINUTES` | Auth | `15` | |
| `REFRESH_TOKEN_TTL_DAYS` | Auth | `7` | |
| `INTERNAL_SERVICE_TOKEN` | all | random 32 bytes | shared secret |
| `AUTH_INTERNAL_URL` | Issue | `http://auth-api:8000` | |
| `ISSUE_INTERNAL_URL` | Activity | `http://issue-api:8000` | |
| `INTERNAL_HTTP_TIMEOUT_SECONDS` | Issue, Activity | `2` | |
| `ASSIGNEE_CACHE_TTL_SECONDS` | Issue | `60` | |
| `OUTBOX_POLL_INTERVAL_SECONDS` | Auth, Issue workers | `1` | |
| `EMAIL_SENDER` | Notification | `log` | `ses` on AWS |
| `SES_FROM_ADDRESS` | Notification | — | AWS only |
| `AWS_REGION` | Notification | — | AWS only |
| `APP_BASE_URL` | Notification | `http://localhost:5173` | CloudFront URL on AWS |
| `LOG_LEVEL` | all | `INFO` | |
| `CORS_ALLOWED_ORIGIN` | gateway | `http://localhost:5173` | CloudFront domain on AWS |
| `VITE_API_BASE_URL` | frontend (build time) | `http://localhost:8080` | |

Each service ships a `.env.example`. Real `.env` files and `infra/keys/` are git-ignored.

### 11.2 Secrets by environment

| Secret | Local | AWS |
|---|---|---|
| DB passwords | `.env` and `init-db.sql` | Secrets Manager, injected into the task definition |
| JWT keys | `gen-keys.sh` → `infra/keys/` | Secrets Manager |
| Service token, broker credentials | `.env` | Secrets Manager or SSM SecureString |
| AWS deploy keys | — | GitLab masked, protected variables `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION` |

---

## 12. Deployment and CI/CD

### 12.1 Docker Compose (local)

| Container | Image / command | Port (host) | Depends on |
|---|---|---|---|
| `gateway` | `nginx:1.27-alpine` with `infra/nginx.conf` | 8080 | the four API containers |
| `postgres` | `postgres:17`, runs `init-db.sql` (4 databases, 4 users) | 5432 | — |
| `rabbitmq` | `rabbitmq:3.13-management`, loads `definitions.json` | 5672, 15672 | — |
| `auth-api`, `issue-api`, `activity-api`, `notification-api` | service image, uvicorn | — | postgres (healthy) |
| `auth-worker`, `issue-worker` | service image, `python -m app.worker` (relay) | — | postgres, rabbitmq |
| `activity-worker`, `notification-worker` | service image, `python -m app.worker` (consumer) | — | postgres, rabbitmq |

- Healthchecks: `pg_isready`, `rabbitmq-diagnostics ping`, and `GET /health` for the APIs.
- Migrations: `infra/scripts/migrate.sh` runs `docker compose run --rm <svc>-api alembic upgrade head` for each service.
- The frontend runs with `npm run dev` (Vite, port 5173) against the gateway.

### 12.2 GitLab CI

Stages: `lint` → `test` → `build` → `e2e` → `push` → `deploy`.

| Job | Rules | Script |
|---|---|---|
| `<svc>:lint-test` (×4) | MR or default branch, and `changes: services/<svc>/**, libs/common/**` | `ruff check`, `ruff format --check`, `mypy app`, `pytest`, with a `postgres:17` service |
| `<svc>:build` (×4) | same | `docker build -f services/<svc>/Dockerfile .` |
| `frontend` | `changes: frontend/**` | `npm ci`, `npm run lint`, `npm run build`; artifact `frontend/dist` |
| `contracts` | `changes: contracts/**` | validate sample events against the schemas |
| `e2e` | MR and default branch | docker-in-docker: `docker compose up`, migrate, seed, then Playwright in `mcr.microsoft.com/playwright` |
| `<svc>:push` (×4, Phase 7) | default branch | tag `$CI_COMMIT_SHORT_SHA`, push to ECR |
| `deploy-staging` (Phase 7) | default branch, automatic | `infra/scripts/deploy.sh staging`, then E2E against staging |
| `deploy-production` (Phase 7) | default branch, `when: manual` | `infra/scripts/deploy.sh production` |

### 12.3 Terraform (Phase 7)

```text
infra/terraform/
├── main.tf, variables.tf, outputs.tf, versions.tf
├── envs/staging.tfvars, envs/production.tfvars
└── modules/
    ├── network/     VPC, 2 public + 2 private subnets, 1 NAT gateway
    ├── ecr/         4 repositories
    ├── rds/         single-AZ PostgreSQL 17, private, security group from ECS only
    ├── mq/          RabbitMQ broker (Amazon MQ or EC2, per the open decision)
    ├── ecs/         cluster, task definitions, 8 services (api + worker per service)
    ├── alb/         listener, target groups, rules (section 8.2)
    ├── frontend/    S3 bucket (private) + CloudFront with Origin Access Control
    ├── ses/         sender identity
    └── secrets/     Secrets Manager / SSM entries
```

### 12.4 `deploy.sh <env>`
1. Log in to ECR; build, tag and push all four images with the commit SHA.
2. Run `alembic upgrade head` as a one-off ECS task per service; stop if any fails.
3. Update the eight ECS services to the new task definitions and wait until they're stable.
4. Run `aws s3 sync frontend/dist s3://<bucket> --delete`, then a CloudFront invalidation of `/*`.
5. First deployment only: run `python -m app.backfill` for Auth and Issue as one-off tasks once the workers are running.

**Rollback:** redeploy the previous image tag (step 3 only). Migrations must be backward compatible with the previous release (add columns first, remove them in a later release); `alembic downgrade` is used only in an emergency.

---

## 13. Testing Strategy

| Level | Tool | Scope |
|---|---|---|
| Unit | pytest | pure functions: `rank_between`, label normalisation, change detection, mention extraction, fan-out builder, `describeEntry` (Vitest) |
| Integration | pytest + real Postgres (`<svc>_test` database, migrated per session, transaction rolled back per test) | routers → services → DB, with fake clients and a fake publisher |
| Contract | jsonschema | sample events validate against `contracts/` |
| E2E | Playwright | log in → create project and issue → comment → filter list |

**Key test cases**

| Service | Cases |
|---|---|
| Auth | duplicate register → 409; wrong password → 401; refresh with an access token → 401; deleted or disabled user can't log in or refresh; batch returns "Deleted user" without a username; outbox row in the same transaction; token verified through `libs/common`; relay marks rows published |
| Issue | parallel creates produce consecutive unique keys; assignee validation (valid / invalid / Auth down → 503); reporter-only delete; filter combinations and title search; no event on a no-op update; one active sprint; completion moves only unfinished issues and emits one event each; `rank_between` properties (strictly between, stable ordering, rebalance); one-level subtasks; parent immutability; delete parent → 409; link pair ordering and uniqueness; label limits |
| Activity | event-to-entry mapping table; idempotent reprocessing, including a duplicate `issue.created`; cursor pagination and ordering by `occurred_at`; author-only edit; unknown issue → 404; mention extraction; repeated failure ends in the DLQ |
| Notification | table-driven fan-out (assignment, status, comment, mention, actor excluded, mention + watcher collapsed to one); deleted recipients skipped; replayed `user.registered` and `issue.created` are harmless; fake email sender; failing handler ends in the DLQ |
| Frontend | `useUsers` fallback, 401 refresh-once, board rollback |

---

## 14. Logging and Observability

### 14.1 Log format
One JSON object per line on stdout. On AWS, CloudWatch Logs collects them through the `awslogs` driver.
```json
{"ts": "2026-11-13T14:05:12.481Z", "level": "INFO", "service": "issue",
 "request_id": "c1d2e3f4", "event": "issue.created", "issue_id": "...",
 "method": "POST", "path": "/api/issues", "status": 201, "duration_ms": 38}
```
Passwords, tokens and email bodies are never logged. An `email` log line from `LogEmailSender` includes the recipient, subject and body locally only.

### 14.2 Request ID propagation
```text
Gateway  : X-Request-ID = incoming header or generated $request_id
Service  : RequestIDMiddleware stores it in a context variable -> every log line
Sync call: httpx client forwards X-Request-ID to /internal/*
Event    : build_event() copies it into meta.request_id
Consumer : logs meta.request_id with every handler log line
SPA      : sends its own X-Request-ID; it is shown in error toasts for support
```

### 14.3 Health checks

| Process | Endpoint / check | Healthy when |
|---|---|---|
| API | `GET /health` | `SELECT 1` succeeds → 200 `{"status": "ok", "db": "ok"}` |
| Worker | `python -m app.health` (container healthcheck) | database reachable and broker connection open |

### 14.4 Operational monitoring
- RabbitMQ management UI (port 15672 locally): watch queue depth and DLQ counts.
- Outbox lag: count of rows where `published_at IS NULL`, logged by the relay every minute.
- **Assumption (Phase 7):** CloudWatch alarms on DLQ depth > 0, ALB 5xx rate, and ECS task restarts.
