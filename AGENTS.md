# AGENTS.md — NevoStream Backend

## 1. Project Overview

NevoStream is a video streaming platform built with FastAPI.

The backend consists of three independently deployable services:

1. Auth Service
2. Video & Moderation Service
3. Engagement Service

### Technology Stack

| Component | Technology |
|---|---|
| Backend | FastAPI |
| Language | Python |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Authentication | Firebase Authentication |
| Token verification | Firebase Admin SDK |
| Video storage and delivery | Bunny |
| AI moderation | AI moderation model |
| Message broker | RabbitMQ |
| Cache | Redis |
| Deployment | Docker Compose |
| Reverse proxy | Nginx |
| Infrastructure | AWS EC2 and AWS RDS |

Use the agreed technology stack. Do not introduce additional infrastructure without a clear requirement.

---

## 2. Service Responsibilities

### Auth Service

Responsible for:

- Firebase ID token verification.
- Mapping Firebase identities to internal users.
- User profile management.
- Roles and permissions.
- Account status and restrictions.
- Administrative user management.
- Channel profiles, subscriptions, subscription privacy, notification preferences and inbox records. These FSD capabilities remain within the three-service architecture; Auth owns their user-facing state.

### Video & Moderation Service

Responsible for:

- Video metadata and CRUD operations.
- Upload authorization and lifecycle management.
- Bunny integration and webhook handling.
- Video version management.
- Playback information.
- Categories and tags.
- AI moderation.
- Admin approval and rejection.
- Video visibility and publishing.
- Discovery feeds, search, viewing-level filtering, reports, appeals, view events, and creator analytics.

### Engagement Service

Responsible for:

- Video likes and unlikes.
- Comments and replies.
- Comment editing and deletion.
- Like and comment counts.
- Authenticated and guest interactions.
- Comment reports and moderation.

Each service owns its application code, database, API, and migrations.

Services communicate through APIs or asynchronous events. Do not directly access another service's database or create cross-service foreign keys.

Do not introduce additional services without an explicit requirement.

---

## 3. Project Structure

Use a monorepo with separate service directories.

```text
nevostream-backend/
├── auth-service/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
│
├── video-service/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── integrations/
│   │   │   └── bunny/
│   │   ├── workers/
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
│
├── engagement-service/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
│
├── nginx/
│   └── nginx.conf
├── docker-compose.yml
├── .env.example
├── .gitignore
└── AGENTS.md
```

Use these modules where appropriate:

- `api/` — Routes and endpoints.
- `core/` — Configuration, database connections, and security.
- `models/` — SQLAlchemy models.
- `schemas/` — Pydantic request and response schemas.
- `services/` — Business logic and database operations.
- `integrations/` — External provider integrations.
- `workers/` — Background processing.

Do not create a mandatory repository layer. Keep database operations in service modules unless a separate abstraction provides a clear benefit.

---

## 4. Authentication

Firebase Authentication handles user authentication on the frontend.

### Authentication Flow

1. Frontend authenticates users using Firebase, including Google and Apple sign-in offered by the FSD.
2. Firebase returns an ID token.
3. Frontend sends the token to the backend:

```http
Authorization: Bearer <firebase_id_token>
```

4. Backend verifies the token using Firebase Admin SDK.
5. Auth Service resolves the Firebase UID to an internal application user.
6. Backend uses the internal user ID for application operations.

### Requirements

- Verify Firebase ID tokens before trusting authenticated identities.
- Validate token authenticity and expiration.
- Create or resolve internal user records as appropriate.
- Manage roles, permissions, and account status in the Auth Service.
- Never trust a client-provided Firebase UID as authentication.
- Use trusted identity propagation between services.
- Authenticate internal service-to-service requests.

Do not implement backend email/password authentication, custom Google OAuth, custom login tokens, or refresh-token management.

The existing repository still has a single-service auth prototype with email/password and custom JWT endpoints. Inspect and preserve its current API contracts until an explicit migration replaces them with the target Firebase flow. Do not present the target three-service architecture as already implemented.

---

## 5. Guest Sessions

Guest session IDs are generated and managed entirely by the frontend.

The backend must not generate or manage guest session lifecycle or expiration.

### Requirements

- Accept frontend-provided guest session IDs for permitted guest operations.
- Validate their format and length.
- Apply appropriate rate limits.
- Treat guest session IDs as untrusted identifiers, not authenticated identities.
- Never use guest IDs to grant access to protected user data or administrative operations.

### Guest Engagement

Guests can like and unlike videos during their current frontend-managed session.

The Engagement Service must support:

- Authenticated likes using `user_id`.
- Guest likes using `guest_session_id`.
- Guest unlikes using the same guest session ID.

Each like record must belong to exactly one identity.

Enforce database uniqueness for:

- `(video_id, user_id)`
- `(video_id, guest_session_id)`

Add a database constraint to ensure exactly one identity field is populated.

The FSD says guest likes should sync after sign-in, while the initial architecture excludes guest-to-user like migration. Keep guest likes separate until the product rule, identity linking, and duplicate handling are decided; do not claim automatic sync is implemented.

---

## 6. Video Upload and Bunny Integration

Validate MP4, maximum 4 GB, and maximum 60 minutes. Submission requires a processed upload, nonempty title of at most 100 characters, category, and content rating; description and generated/custom thumbnails are optional. Authorize image uploads without storing image bytes in PostgreSQL.

Bunny handles video storage, processing, and delivery.

Videos are uploaded directly from the frontend to Bunny.

### Upload Flow

1. Frontend requests upload authorization from the Video Service.
2. Backend validates the request and upload permissions.
3. Video Service creates the required file and video records.
4. Video Service requests upload authorization from Bunny using server-side credentials.
5. Backend returns the required upload information to the frontend.
6. Frontend uploads the video binary directly to Bunny.
7. Bunny processes the uploaded video.
8. Bunny sends webhook notifications to the Video Service.
9. Video Service validates the webhook and updates the upload status.
10. After successful upload and required processing, the file is attached to the corresponding video version.

### Requirements

- Never proxy large video binaries through FastAPI.
- Do not store video binaries in PostgreSQL or on the application server.
- Do not use AWS S3 for video storage or delivery.
- Keep Bunny credentials on the backend.
- Validate upload ownership before attaching media.
- Only successfully processed uploads can proceed to moderation.
- Failed uploads must not replace an existing active video version.
- Handle duplicate webhook notifications safely.
- Do not trust frontend completion requests as proof of successful Bunny processing.

Keep upload lifecycle management within the Video Service.

---

## 7. Video Versioning and Approval Workflow

The Video Service must maintain video versions so that updates do not interrupt access to an already approved video.

### Initial Video Upload

1. User initiates a video upload.
2. Backend creates the required file record and video record.
3. Frontend uploads the video directly to Bunny.
4. After successful upload and processing, the file is attached to the corresponding video version.
5. The video version proceeds to AI moderation.
6. If AI moderation passes, the version moves to admin approval.
7. An authorized admin approves or rejects the version.
8. Once approved, the version becomes active and available to users.

Only an approved version can be published.

### Updating an Approved Video

When a customer updates an already approved video:

1. Create a new video version for the updated content.
2. Upload the new media to Bunny.
3. Attach the successfully processed file to the new version.
4. Send the new version through the same AI moderation and admin approval workflow.
5. Keep the previously approved version active and accessible while the new version is being reviewed.
6. If the new version passes AI moderation and receives admin approval, make it the active version.
7. Retain the previous version according to the project's version-retention policy.

If the new version fails AI moderation or is rejected by an admin, it must not replace the active version.

Metadata or thumbnail edits to a published video also require a reviewable candidate; they may reuse the processed file. File replacement requires a fresh upload and full review. The FSD's replacement-file warning says the video is hidden during review, conflicting with this section's approved-version continuity rule and the FSD's metadata-edit text. Keep the active approved version public during review unless product owners explicitly change that rule. Review-time examples are expectations, not guarantees.

### Mandatory Versioning Rules

- Maintain a clear distinction between a video and its versions.
- Track which version is currently active.
- Keep the previously approved version accessible until its replacement is approved.
- Do not expose pending or rejected versions to normal users.
- Only an approved version can become active.
- Switching the active version must be atomic.
- Updating video metadata must not unintentionally replace the active media version.
- Ensure playback and video detail APIs resolve the active approved version.
- Do not delete or invalidate the existing active version when a new version is created.

### Moderation Order

Every new video version must pass AI moderation before entering the admin approval stage.

The backend must enforce this order. Admin approval cannot bypass AI moderation.

### Suggested Version Statuses

Use statuses that clearly represent the workflow:

- `UPLOADING`
- `PROCESSING`
- `AI_MODERATION_PENDING`
- `AI_MODERATION_FAILED`
- `PENDING_ADMIN_APPROVAL`
- `REJECTED`
- `APPROVED`
- `ACTIVE`

Use only the statuses needed by the implementation. Enforce valid status transitions in backend business logic.

Expose owner-only processing/review/published/rejected status and rejection reasons in My Videos. Support editing and confirmed deletion. Keep moderation reports, admin decision reasons, actors, and timestamps. A rejected video can be appealed once with a reason of 20–500 characters; clarify whether a later rejected version resets the one-appeal limit before implementing that edge case.

---

## 8. Engagement Service

The Engagement Service owns likes and comments.

### Likes

Support:

- Authenticated like and unlike.
- Guest like and unlike.
- Checking whether an identity has liked a video.
- Maintaining engagement counts.

Use database constraints to prevent duplicate likes.

Make like/unlike idempotent and keep counts correct under retries.

### Comments and Replies

Support:

- Creating comments.
- Retrieving comments and replies.
- Editing own comments.
- Deleting own comments.
- Creating replies.
- Authorized moderation actions where required.

Validate comment ownership before editing or deleting.

Use a parent-comment relationship for replies.

Guests cannot comment or reply. Record moderator removals and reasons. Define reply depth before allowing threads beyond a parent comment.

### Reports

Video reports require one reason: inappropriate content, spam, hate speech, violence, copyright infringement, or other. Optional detail is limited to 300 characters. Comment reports require one reason: spam, harassment/bullying, hate speech, violence/threats, inappropriate content, or other. Keep reporter identity private and restrict moderator access. Guest sign-in for video reports is marked “To Be Confirmed” in the FSD; settle that rule and the comment-report rule before implementation.

---

## 9. Database Architecture

Use AWS RDS PostgreSQL.

Initially, use one RDS instance with three separate logical databases:

- `auth_db`
- `video_db`
- `engagement_db`

| Service | Database |
|---|---|
| Auth Service | `auth_db` |
| Video & Moderation Service | `video_db` |
| Engagement Service | `engagement_db` |

### Requirements

- Each service must have its own database credentials.
- Each service owns its Alembic migrations.
- Do not directly access another service's tables.
- Do not create cross-service foreign keys.
- Do not perform cross-database joins.
- Use external IDs such as `user_id` and `video_id` to reference records owned by other services.
- Use APIs or events when information from another service is required.
- Do not use a shared database superuser for application connections.

Separate logical databases provide logical ownership, not complete physical isolation.

### Production Security

- Use the private RDS endpoint.
- Do not expose RDS publicly.
- Restrict access through AWS security groups.
- Store credentials securely.
- Configure backups and database monitoring.

Do not run PostgreSQL inside Docker Compose.

---

## 10. Redis and RabbitMQ

### Redis

Use Redis for:

- API caching.
- Rate limiting.
- Temporary counters.
- Frequently accessed metadata.
- Short-lived application data.

PostgreSQL remains the persistent source of truth.

Do not use Redis as the only storage for important application records.

### RabbitMQ

Use RabbitMQ for asynchronous communication and background event processing where required.

Appropriate use cases include:

- Video lifecycle events.
- Video moderation processing.
- Engagement counter updates.
- Notification triggers.
- Background processing.

Example event names:

- `video.uploaded`
- `video.processing_completed`
- `video.ai_moderation_passed`
- `video.ai_moderation_failed`
- `video.version_approved`
- `video.version_activated`
- `like.created`
- `like.removed`
- `comment.created`
- `comment.deleted`

Requirements:

- Use durable queues and persistent messages where required.
- Acknowledge messages only after successful processing.
- Implement retries for transient failures.
- Use dead-letter queues for messages that cannot be processed.
- Make consumers idempotent.
- Expect duplicate message delivery.
- Monitor queue depth and processing failures.
- Use a transactional outbox where reliable database-to-event delivery is required.

Do not use asynchronous messaging for ordinary operations that can be handled directly through APIs and database queries.

Bunny remains responsible for video transcoding and delivery.

---

## 11. API Design

Use versioned REST APIs with the prefix:

`/api/v1/`

Requirements:

- Use appropriate HTTP methods and status codes.
- Validate requests and responses using Pydantic schemas.
- Keep business logic outside route handlers.
- Use consistent response structures.
- Implement pagination for list endpoints.
- Validate ownership and permissions.
- Return meaningful error messages.
- Avoid exposing internal exceptions or sensitive data.
- Maintain existing API contracts unless a change is required.

Organize endpoints by service responsibility.

### Auth Service

- User profile.
- User account.
- Permissions.
- Administrative user management.
- Channel profiles and handle availability. Require display name; limit channel description to 1,000 characters and handle changes to once per 30 days.
- Subscriptions, unsubscribes, subscribed-channel feeds, suggested creators, subscriber counts/growth, and public-only subscriber lists. Private subscribers count toward totals but their identities are hidden.
- Notification preferences and authenticated inbox: unread state, mark-one-read, mark-all-read, and target links. Preferences cover new uploads, replies, mentions, review updates, comments on owned videos, milestones, push, and weekly email digest. External delivery needs configured providers and consent.

### Video Service

- Upload authorization.
- Upload metadata.
- Video CRUD.
- Video versions.
- Video listing and details.
- Playback information.
- Bunny webhooks.
- AI moderation.
- Admin approval and rejection.
- Publishing and visibility.
- Featured, trending, latest, recommended, and related/Up next feeds; category filtering for All, Music, Food, Travel, Tech, Filmmaking, and Live.
- Video/channel/keyword search with suggestions, All/Videos/Channels filters, optional description search, and paginated results. Define ranking explicitly; FSD examples are not formulas.
- Viewing levels `3+`, `7+`, `13+`, `16+`, and `18+`. Enforce the selected maximum on feeds, search, details, and playback. Client device authentication for `18+` does not replace a trusted server age-gating policy.
- Public video reads resolve only the active approved version and include title, description, thumbnail, duration, rating, channel, views, publication time, and Bunny playback data.
- Video reports, appeals, owner-only My Videos, and creator analytics.

### Engagement Service

- Likes and unlikes.
- Like status.
- Comments and replies.
- Comment editing and deletion.
- Engagement counts.
- Comment reports and moderator actions.

The FSD leaves endpoint URLs, payloads, and response samples blank. Design and document contracts for new capabilities; do not treat screen copy or examples as API schemas. Player controls, offline UI, and locally stored guest history belong to the client.

### Analytics and viewing data

Record view/watch-progress events with defined deduplication, privacy, and retention rules to support continue-watching and creator analytics. Analytics need 7/28/90-day and lifetime ranges; previous-period comparisons; views, watch time, new subscribers, average view duration, and top videos; audience geography, viewing-level distribution and activity; topic watch share and traffic sources. Segment audience/content by subscribers versus all viewers. Define metric semantics and export format before implementation.

---

## 12. Docker and Deployment

Use Docker Compose for the initial deployment.

Expected containers:

- Auth Service.
- Video Service.
- Video Worker.
- Engagement Service.
- Redis.
- RabbitMQ.
- Nginx.

The Video Worker uses the Video Service codebase and runs background processing independently.

### Requirements

- Maintain a Dockerfile for each application service.
- Use production-oriented Python images.
- Pin dependency versions.
- Avoid running containers as root where possible.
- Configure health checks and restart policies.
- Use environment variables for configuration.
- Keep internal services on a private Docker network.
- Persist Redis and RabbitMQ data where required.
- Do not expose Redis, RabbitMQ, or internal service ports publicly.
- Do not add PostgreSQL to Docker Compose.

### Nginx

Nginx acts as the public reverse proxy.

- Expose only the required HTTP/HTTPS ports.
- Route requests to the appropriate internal service.
- Use HTTPS in production.

---

## 13. Environment Configuration

Maintain `.env.example` with placeholders for required configuration.

Configuration categories include:

- Application environment.
- Service URLs.
- PostgreSQL connection strings.
- Firebase Admin SDK configuration.
- Bunny credentials.
- AI moderation provider configuration.
- Redis connection.
- RabbitMQ connection.
- Internal service authentication.
- Logging configuration.

Never commit actual environment files, private keys, production passwords, API keys, or access tokens.

Keep secrets server-side.

---

## 14. Security

Apply these requirements across all services:

- Verify Firebase ID tokens.
- Enforce role-based authorization.
- Authenticate internal service communication.
- Validate resource ownership.
- Validate incoming data.
- Apply rate limits to sensitive endpoints.
- Validate Bunny webhooks.
- Protect AI moderation and admin approval operations.
- Never trust client-supplied roles or permissions.
- Do not expose internal credentials.
- Restrict CORS to approved frontend origins.
- Avoid logging tokens, credentials, or sensitive data.
- Enforce important business rules at the database level where applicable.

Guest session IDs must never be treated as authentication credentials.

---

## 15. Testing

Use Pytest for service-level testing.

Test important business workflows and failure cases.

### Auth Service

- Valid and invalid Firebase tokens.
- Expired tokens.
- User identity resolution.
- Permission checks.

### Video Service

- Upload authorization.
- Bunny webhook validation.
- Duplicate webhook handling.
- Processing success and failure.
- File ownership and attachment validation.
- AI moderation success and failure.
- Prevention of admin approval before AI moderation passes.
- Initial video approval.
- Updating an approved video.
- Previous approved version remains accessible during review.
- Rejected new version does not replace the active version.
- New version becomes active only after admin approval.
- Active version switching.

### Engagement Service

- Authenticated likes.
- Guest likes.
- Duplicate like prevention.
- Unlike operations.
- Comment creation.
- Reply creation.
- Ownership validation.
- Comment editing and deletion.

Mock external integrations in ordinary unit tests. Do not require live Firebase, Bunny, or AI provider access for unit tests.

---

## 16. Development Guidelines

All coding agents must follow these instructions:

1. Inspect the existing project structure before making changes.
2. Identify the service responsible for the requested functionality.
3. Follow existing naming conventions and code patterns.
4. Keep changes limited to the requested functionality.
5. Avoid unnecessary abstractions and duplicated logic.
6. Preserve existing API contracts unless changes are required.
7. Add or update migrations when database changes are necessary.
8. Add or update relevant tests.
9. Never access another service's database directly.
10. Never commit credentials or production configuration.
11. Update documentation when architecture or deployment configuration changes.
12. Do not introduce new infrastructure or services without justification.

Before implementing a feature, understand its existing models, APIs, dependencies, and business rules.

Do not rewrite unrelated modules or change existing behavior unnecessarily.

---

## 17. Final Architecture Decisions

1. Use Auth, Video & Moderation, and Engagement services.
2. Use FastAPI for backend APIs.
3. Firebase handles frontend authentication.
4. Backend verifies Firebase ID tokens.
5. Frontend manages guest session IDs and their lifecycle.
6. Guests can like videos using frontend-provided session IDs.
7. Videos are uploaded directly from the frontend to Bunny.
8. Bunny handles video storage, processing, and delivery.
9. Video Service manages upload metadata, Bunny integration, and webhooks.
10. Use video versions to manage initial uploads and subsequent updates.
11. Every new video version must pass AI moderation before admin approval.
12. The previously approved version remains active while an update is under review.
13. A new version becomes active only after admin approval.
14. Use AWS RDS PostgreSQL with three logical databases initially.
15. Each service owns its database and migrations.
16. Use Redis for caching and temporary data.
17. Use RabbitMQ for asynchronous processing and events.
18. Use Docker Compose for the initial deployment.
19. Use Nginx as the public reverse proxy.
20. Do not use AWS S3 for video storage or delivery.
21. Do not run PostgreSQL inside Docker Compose.
22. Do not introduce additional services or infrastructure without a clear requirement.

These instructions are the baseline for all implementation work. Any proposed architectural change must be justified before implementation.
