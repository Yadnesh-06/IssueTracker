# High-Level Design (HLD)
## Issue Tracker - Jira-Style Project and Issue Management

Author: Yadnesh Sirdeshmukh · 13 Nov 2026

| Item | Decision |
|---|---|
| Architecture | Four backend microservices behind one API gateway |
| Initial deployment | Docker Compose (local); AWS ECS Fargate for staging and production |
| Release | All features ship in one iteration; phases are only a build order |

## 1. Purpose and Scope

The system is a web-based issue tracker, similar to Jira, for planning and tracking work in projects. Users create projects, plan sprints, manage issues on a backlog and a drag-and-drop board, discuss them in comments and receive notifications. Microservices separate identity, work tracking, activity history and notifications.

The initial release includes:

- Registration, login, JWT authentication with silent refresh, profile updates and account deletion.
- Projects with unique keys and generated issue keys (for example `SCRUM-1`).
- Issues (Task, Story, Bug) with status, priority, assignee, labels, story points and dates; subtasks one level deep; "Relates to" links.
- Sprints, a backlog and a board with drag-and-drop ordering.
- Issue filters and title search with pagination.
- An activity timeline per issue: markdown comments with `@mentions`, change history and work logs.
- Watchers, plus in-app and email notifications for assignment, status changes, comments and mentions.
- CI/CD through GitLab, AWS deployment and an end-to-end smoke test.

Epics, custom workflows, roles, internal notes and attachments are not in the initial scope.

The microservices structure is a mentor requirement and a learning goal. The expected traffic does not require it.

## 2. Architecture

The React single-page app talks only to the API gateway: Nginx locally, an Application Load Balancer on AWS. The gateway routes each `/api/*` path to the service that owns it. Four FastAPI services keep their data in PostgreSQL, and RabbitMQ carries asynchronous events between them. Each service image runs as an API process and as a background worker.

```text
                       ┌────────────────────────────┐
                       │  React Frontend (SPA)      │
                       └──────────────┬─────────────┘
                                      │ HTTPS /api/* + JWT
                       ┌──────────────▼─────────────┐
                       │  API Gateway               │
                       │  Nginx (local) / ALB (AWS) │
                       └──────────────┬─────────────┘
        ┌───────────────────┬─────────┴─────────┬───────────────────┐
        │                   │                   │                   │
┌───────▼────────┐  ┌───────▼────────┐  ┌───────▼────────┐  ┌───────▼────────┐
│ Auth           │◄─┤ Issue          │◄─┤ Activity       │  │ Notification   │
│ FastAPI        │  │ FastAPI        │  │ FastAPI        │  │ FastAPI        │
└───────┬────────┘  └───────┬────────┘  └───────┬────────┘  └───────┬────────┘
        └───────────────────┴─────────┬─────────┴───────────────────┘
                                      │
                  ┌───────────────────┴───────────────────┐
                  │                                       │
             PostgreSQL                               RabbitMQ
         (database per                            (tracker.events
            service)                             topic exchange)

◄─┤  synchronous internal check (Issue → Auth, Activity → Issue)
```

PostgreSQL runs as one server (one RDS instance on AWS), but each service has its own logical database and database user, and reads and writes only its own data.

## 3. Services

| Service | Responsibilities |
|---|---|
| **Auth Service  FastAPI** | Registration, login, token refresh, JWT signing, profiles, account status and soft deletion, user search and batch name lookup. Owns user identity data, and is the only service that holds the signing key. |
| **Issue Service  FastAPI** | Projects, issues and all their fields, subtasks, links, labels, sprints, backlog and board queries, ordering, filters and title search. Owns the current state of all work items. |
| **Activity Service  FastAPI** | Comments, change history and work logs in one timeline per issue, and the issue's participants. Builds history from Issue events; owns what happened and what was said. |
| **Notification Service  FastAPI** | Watchers, notifications, read status and email delivery. Keeps its own copy of recipients, built from user events, so it never calls Auth. |

Services must not read or modify one another's database tables. They store only the IDs of other services' data and interact through HTTP or RabbitMQ events.

## 4. Communication and Data

| Technology | Purpose |
|---|---|
| HTTP/REST | Frontend APIs through the gateway. |
| Internal HTTP | Two synchronous checks made while a user waits: Issue confirms an assignee with Auth, and Activity confirms an issue exists with Issue. Both use short timeouts and a shared service token, and the gateway never exposes them. |
| RabbitMQ | Asynchronous events on one topic exchange, such as user changes, issue changes and new comments. Each consumer has its own durable queue and a dead-letter queue. |
| PostgreSQL | Authoritative persistent data, with a separate logical database per service. Title search uses PostgreSQL text matching. |

Auth and Issue record each database change and its outgoing event in one transaction (a transactional outbox), and a worker publishes the event after commit. Events may be delivered more than once, so consumers must tolerate duplicates. Failed messages are retried and then moved to a dead-letter queue.

History entries and notifications therefore arrive a moment after the change itself. The frontend refetches the timeline right after an action and again shortly after.

## 5. Security and Authorization

- Passwords are hashed with argon2. Auth issues short-lived access tokens and longer-lived refresh tokens, both JWTs signed with RS256.
- The other services check each token's signature, expiry and type with Auth's public key, without calling Auth. Secrets and private keys are not committed to source control.
- Any signed-in user can create and edit issues and comment. Only a comment's author can edit or delete it, and only an issue's reporter can delete the issue. There are no roles.
- Each service enforces the permissions for its own operations.
- Disabled or deleted users cannot log in or refresh tokens. A deleted account keeps its ID so history stays intact, and it is shown as "Deleted user".
- Internal endpoints require a shared service token and are never routed by the gateway.

## 6. Key Design Decisions

- Four services are used, split by data ownership: identity, current work state, history and discussion, and notifications.
- Projects, sprints, the board, labels and search are modules inside the Issue Service. Separate services for them would add complexity without benefit.
- Comments and history share the Activity Service because they form one timeline; a separate Comment service was dropped.
- PostgreSQL is the source of truth. Title search uses PostgreSQL itself, so a separate search service is unnecessary.
- Only two synchronous calls are allowed between services; everything else is asynchronous.
- Docker Compose is used for local development; AWS is used for staging and production.

## 7. Implementation Boundary

This HLD defines the major components and how they interact. Detailed API contracts, database schemas, event payloads, queue configuration, token lifecycle, gateway routes and deployment infrastructure are documented in the LLD and service-specific documentation.
