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
| Authentication | Direct Apple and Google sign-in |
| Token verification | Provider public keys and Auth-issued JWTs |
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

- Apple and Google sign-in verification.
- Internal user accounts and NevoStream JWTs.
- User profile management.
- Roles and permissions.
- Account status and restrictions.
- Administrative user management.
- Channel profiles, subscriptions, subscription privacy, notification preferences and inbox records. These FSD capabilities remain within the three-service architecture; Auth owns their user-facing state.
- Subscriber join/leave history, notification device registrations and delivery attempts, and attributable account/role/verification audit events.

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
- Discovery feeds, search, viewing-level filtering, reports, appeals, bookmarks, playback events, viewing progress, and creator analytics.

### Engagement Service

Responsible for:

- Video likes and unlikes.
- Comments and replies.
- Comment editing and deletion.
- Like and comment counts.
- Authenticated and guest interactions.
- Comment reports and moderation.
- Comment likes and their counts.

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

The target system uses Apple and Google directly for sign-in. The Auth Service verifies their credentials, manages users and issues NevoStream JWTs. Firebase and other authentication brokers are not part of the target system.

### Sign-in steps

1. The frontend starts Apple or Google sign-in and sends the resulting credential to an Auth endpoint over HTTPS.
2. Auth verifies the credential with the provider's public keys. If the flow returns an authorization code, Auth exchanges it with the provider using server-side credentials.
3. Auth finds or creates the internal user, checks that the account is active and issues NevoStream access and refresh credentials.
4. The frontend sends `Authorization: Bearer <nevostream_access_token>` on protected requests. Provider credentials are only for sign-in; they must not grant direct access to Video or Engagement APIs.

### Verify Apple and Google credentials

- Configure the correct client IDs, origins and redirect URLs for each environment. Keep provider secrets and Apple private keys on the server.
- Check the provider signature, issuer, intended client ID (`aud`), expiry and issue time. Check the sign-in `nonce` when used. Allow only expected signing algorithms and handle provider key rotation.
- For redirect/code flows, use short-lived, single-use `state` and `nonce` values tied to the initiating session. Use PKCE where supported. Check Google's callback CSRF token when using its POST callback.
- Identify an account by the verified provider `sub`, stored as a unique `(provider, provider_subject)` link to an internal user. Email can change and must not be used to merge accounts automatically.
- Link Apple and Google identities to the same user only through an explicit, authenticated account-linking flow. Apple may return the user's name only once and may use a private relay email; allow profile completion later.

### Issue and check NevoStream tokens

- Only Auth issues NevoStream JWTs. Use short-lived access tokens with internal user ID (`sub`), issuer, audience, issue time, not-before time, expiry, unique ID and token type.
- Every protected service checks the JWT signature, fixed allowed algorithm, key ID and required claims. Reject expired tokens, provider tokens and refresh tokens as access tokens. Protect and rotate signing keys; share verification material only with trusted services.
- Define refresh-token lifetime. Store only unique hashed refresh credentials or identifiers in Auth-owned persistent storage. Rotation must stay within the same user and token family, reject replay/revoked tokens, handle concurrent refresh deterministically, and support logout and account-disable revocation.
- Auth owns account deletion tombstones and propagates disable/delete events to Video and Engagement. Revoke refresh families and invalidate status caches; public content reads must recheck trusted account eligibility until propagation completes. Audit staff role, restriction, verification, and status changes with an attributable actor.
- Check current account status and permissions from trusted Auth state or a short-lived cache with invalidation. Auth owns roles, permissions and restrictions. Authenticate internal service calls; never trust client-supplied identity headers.
- Rate-limit sign-in, refresh and linking. Restrict CORS, protect cookie-based flows against CSRF, and never log tokens, authorization codes or secrets.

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

Signing in alone does not merge likes. When the signed-in user taps Like on a video, the frontend may send its current guest session ID; Engagement derives `user_id` from the verified JWT, never from a client-supplied user ID. If that guest ID liked the same video, convert the guest like to a user like. If both likes already exist, retain one user like and remove the guest duplicate. Make the operation atomic and idempotent, including count changes. The guest ID remains an untrusted continuity claim; validate and rate-limit it.

---

## 6. Video Upload and Bunny Integration

Validate MP4, maximum 4,000,000,000 bytes (decimal 4 GB), and maximum 60 minutes. Submission requires a processed upload, nonempty title of at most 100 characters, category, and content rating; description and generated/custom thumbnails are optional. Authorize image uploads without storing image bytes in PostgreSQL.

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
- Match each upload session's file to its version and verify owner before attachment. The frontend supplies the original filename and upload progress/resumable state; Bunny confirms file metadata, duration, resolution and processing. The Video Service authorizes cancellation and rejects stale callbacks or invalid status transitions. Pause/resume/cancel behavior belongs to each supported client and Bunny transfer flow. A separate webhook-event table is not required.

Keep upload lifecycle management within the Video Service.

---

## 7. Video Versioning and Approval Workflow

The Video Service maintains immutable submitted versions. Metadata edits keep the old approved version public during review; replacement-file review hides public access until approval or explicit admin restoration.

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
2. For file replacement, upload new media to Bunny; metadata-only edits may reuse the existing processed file.
3. Attach the successfully processed file to a replacement version.
4. Send the new version through the same AI moderation and admin approval workflow.
5. Keep the previously approved version as the active approved snapshot. During metadata review it remains public; during file-replacement review public access is hidden.
6. If the new version passes AI moderation and receives admin approval, make it the active version.
7. Retain the previous version according to the project's version-retention policy.

If the new version fails AI moderation or is rejected by an admin, it must not replace the active version. A failed file-replacement review leaves the video hidden until an admin explicitly restores visibility.

Metadata or thumbnail edits to a published video require a new reviewable version and may reuse the processed file. File replacement requires a fresh upload and full review. Freeze submitted title, description, rating, tags, selected thumbnail bytes/storage identity, and file identity. Keep immutable AI/admin decisions, actors, decision times, and structured public rejection code, explanation, and policy link. Approval must check the latest intended submission before atomic activation; an old decision cannot approve a newer candidate. Review-time examples are expectations, not guarantees.

### Mandatory Versioning Rules

- Maintain a clear distinction between a video and its versions.
- Track which version is currently active.
- Keep the previously approved snapshot active during review; expose it publicly during metadata review and hide public access during file-replacement review.
- Do not expose pending or rejected versions to normal users.
- Only an approved version can become active.
- Switching the active version must be atomic.
- Updating video metadata must not unintentionally replace the active media version.
- Ensure playback and video detail APIs resolve the active approved version.
- Do not delete or invalidate the existing approved snapshot when a new version is created.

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

Expose owner-only processing/review/published/rejected status and rejection reasons in My Videos. Support editing and confirmed deletion. Keep moderation reports, admin decision reasons, actors, and timestamps. An authenticated owner may submit one appeal per permanent video, including across later rejected versions, with a 20–500-character reason. Bind it to an eligible, exact rejected review outcome; retain appeal decision, reason, and timestamps. Reject concurrent duplicates and ineligible appeals.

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

Guests cannot comment, reply, or like comments. Enforce same-video parentage and prevent self-parenting. Allow one reply level, and keep comment owner, video, and parent immutable after creation. Soft deletion or moderator removal preserves the thread without revealing removed text; record moderator removals and reasons. Comment creation time and unique authenticated comment likes support comment age and counts.

### Reports

Video reports require one reason: inappropriate content, spam, hate speech, violence, copyright infringement, or other. Optional detail is limited to 300 characters. Comment reports require one reason: spam, harassment/bullying, hate speech, violence/threats, inappropriate content, or other. Only signed-in users may submit either report. Keep reporter identity private and restrict moderator access.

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
- Use the DBML as the target logical schema, not as proof that SQL constraints or services have been implemented. Generate required UUIDs and UTC timestamps in application services, and enforce DBML checks, composite relationships, uniqueness, and status transitions in migrations and owning service transactions.
- Validate supported statuses and the five ratings, nonblank required fields, positive measurements, and the decimal upload limit. Add query indexes based on real feed, search, notification, comment, subscriber, and analytics queries; review telemetry retention and staging query plans against agreed latency targets.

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

- Apple and Google sign-in, NevoStream token refresh and logout.
- User profile.
- User account.
- Permissions.
- Administrative user management.
- Channel profiles and handle availability. Require display name; limit channel description to 1,000 characters and handle changes to once per 30 days.
- Subscriptions, unsubscribes, subscribed-channel feeds, suggested creators, subscriber counts/growth, and public-only subscriber lists. Private subscribers count toward totals but their identities are hidden.
- Subscriptions retain join/leave history. Gross joins include rejoins, net growth is joins minus leaves, and new subscribers are distinct users whose first join to that channel is in the period. Use UTC 7/28/90-day periods and equal preceding comparison periods.
- Notification preferences and authenticated inbox: unread state, mark-one-read, mark-all-read, and version-specific target links. Preferences cover new uploads, replies, mentions, review updates, comments on owned videos, milestones, push, and weekly email digest. Default switches must be non-null. Use FCM for push; bind encrypted device tokens to the authenticated current user, revoke on logout/rotation/reassignment, and deduplicate in-app creation and delivery attempts. The email digest provider is under planning and delivery also requires consent.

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
- Authenticated video bookmarks, unique per user/video.

### Engagement Service

- Likes and unlikes.
- Like status.
- Comments and replies.
- Comment editing and deletion.
- Engagement counts.
- Authenticated comment likes and comment-like counts.
- Comment reports and moderator actions.

The FSD leaves endpoint URLs, payloads, and response samples blank. Design and document contracts for new capabilities; do not treat screen copy or examples as API schemas. Player controls, offline UI, and locally stored guest history belong to the client.

### Analytics and viewing data

Bunny supplies displayed views, watch time, and average view duration. For 7/28/90-day UTC ranges, use Bunny statistics and equal-length previous periods. For Lifetime, cumulative Bunny video-detail totals are sufficient; no lifetime historical chart or previous-period comparison is required. Sum each distinct Bunny file GUID once across a permanent video's versions so metadata-only versions cannot double-count a file. A separate Bunny statistics-interval table is not required.

Video Service playback-start and incremental-progress events supply audience country/city, selected viewing level, traffic source, subscriber status at event time, topic attribution, activity heatmaps, and continue-watching. Deduplicate starts and progress samples, reject out-of-order sequences, retain unknown values explicitly, and freeze topic attribution at event time. Subscriber percentage of views uses distinct first-party playback starts by subscribers divided by all distinct first-party playback starts in the same period; label it separately from Bunny view totals. Define event privacy, retention, and export format before implementation. Continue-watching progress is bound to the viewed version and ordered across devices; replacement starts fresh and old-file writes are rejected, while a newer deliberate rewind is retained.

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
- Apple and Google client IDs, redirect URLs and server-side credentials.
- NevoStream JWT signing keys, issuer, audiences and token lifetimes.
- Bunny credentials.
- FCM push credentials and device-token encryption keys. Email provider configuration remains under planning.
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

- Verify Apple and Google credentials at sign-in and NevoStream JWTs on protected requests.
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

- Valid, invalid and expired Apple and Google credentials.
- Wrong signature, issuer, audience, nonce, state and callback CSRF token.
- Provider identity resolution and account-linking conflicts.
- Access-token verification, refresh rotation/reuse, logout, disabled accounts and permission checks.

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
- Previous approved version remains public during metadata review; file replacement hides public access.
- Rejected new version does not replace the active version.
- Rejected file replacement remains hidden until explicit admin restoration.
- New version becomes active only after admin approval.
- Active version switching.
- Immutable reviewed snapshots and thumbnail bytes, latest-submission checks, one appeal per permanent video, version-bound progress, and Bunny/first-party analytics source mapping.

### Engagement Service

- Authenticated likes.
- Guest likes.
- Duplicate like prevention.
- Guest-like merge only on authenticated Like for the same video, with idempotent count reconciliation.
- Unlike operations.
- Comment creation.
- Reply creation.
- Ownership validation.
- Comment editing and deletion.
- Same-video and self-parent validation, one reply level, comment likes, and removed-text privacy.

Mock external integrations in ordinary unit tests. Do not require live Apple, Google, Bunny, or AI provider access for unit tests.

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
3. Apple and Google handle sign-in directly; the target system does not use Firebase.
4. Auth Service verifies provider credentials and issues NevoStream JWTs.
5. Frontend manages guest session IDs and their lifecycle.
6. Guests can like videos using frontend-provided session IDs.
7. Videos are uploaded directly from the frontend to Bunny.
8. Bunny handles video storage, processing, and delivery.
9. Video Service manages upload metadata, Bunny integration, and webhooks.
10. Use video versions to manage initial uploads and subsequent updates.
11. Every new video version must pass AI moderation before admin approval.
12. The previously approved snapshot remains active during review; metadata review leaves it public, while file-replacement review hides public access until approval or explicit admin restoration after failure.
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
23. Merge a guest video like only when the signed-in user taps Like for that video and supplies the current frontend guest session ID; derive the user ID from the JWT.
24. Allow one appeal per permanent video, tied to an exact eligible rejected review, even after later rejected versions.
25. Use Bunny for displayed views, watch time, and average duration; use first-party playback events for audience segments and progress. FCM is the push provider; the email provider remains under planning.

These instructions are the baseline for all implementation work. Any proposed architectural change must be justified before implementation.
