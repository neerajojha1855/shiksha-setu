# Shiksha Setu architecture

## System topology

The repository is a two-application workspace connected by a backend-authoritative School–Donor Exchange Middleware:

```text
frontend (React/Vite/TypeScript)
        |
        | HTTPS JSON API (+ Idempotency-Key + JWT)
        v
backend (FastAPI Middleware)
  ├── Edge Guards: JWT AuthN, RoleGuard, Idempotency-Key, AI Rate Limiter, PII Scrubber
  ├── Mediation Core: School Verification Gate, Matching Engine, ACID Reservation Ledger
  ├── Fulfillment & Impact: Evidence-Backed Distribution FSM, TTL Expiry Sweeper, Verified Impact Ledger
  └── Advisory AI Adapter: Groq (openai/gpt-oss-120b)
        |
        +---> Neon PostgreSQL (Pooled Runtime / Direct Migrations)
        +---> Cloudinary (Server-side Image & Evidence Storage)
```

The frontend owns presentation, route UX (`ProtectedRoute`, `RoleGate`), and API calls. The backend is the sole authority for validation, authorization, workflow transitions, inventory allocation, idempotency, and verified impact metrics. Database schema changes are managed through Alembic migrations (`0001`–`0011`).

## Middleware layers implemented

### 1. Edge & cross-cutting guards
- **Authentication & authorization:** Short-lived JWT access tokens + hashed, rotating `auth_sessions` refresh tokens. `require_roles` and `require_self_or_roles` enforce role and ownership boundaries server-side.
- **Idempotency-Key protection:** `idempotency_records` + `app/services/idempotency.py` replay original responses on matching `(actor_id, idempotency_key, method, path, request_hash)` for match acceptance and reservation creation, rejecting conflicting payloads with `409 Conflict`.
- **AI rate limiting & PII scrubbing:** Sliding-window per-user rate limiting on `/api/ai/*` and deterministic `scrub_pii()` redaction of emails, phone numbers, and URLs before external LLM calls.
- **Startup validation:** FastAPI `lifespan` checks production invariants (`JWT_SECRET_KEY`, `DATABASE_URL`, `GROQ_API_KEY`).

### 2. Hybrid intelligence & matching
- **Advisory AI (`app/ai.py`, `app/routers/ai.py`):** `GroqLLMProvider` (`https://api.groq.com/openai/v1`, `openai/gpt-oss-120b`) runs behind the `LLMProvider` interface with `15s` timeouts, bounded retries, TTL response caching, and strict Pydantic output validation.
- **Exposed AI actions:** `/api/ai/health`, `/api/ai/classify-donation`, `/api/ai/summarize-need`, `/api/ai/explain-match` (grounded strictly in stored `match_factors`), and `/api/ai/summarize-impact` (grounded strictly in verified DB metrics).
- **Matching Engine (`app/matching.py`):** Hard compatibility gates (`category`, `CONDITION_RANK`, remaining quantity, regional/logistics compatibility) run before weighted `0–100` scoring. Core workflows continue functioning when AI is disabled or unavailable.

### 3. Concurrency-safe inventory & anti-waste reservation ledger
- **ACID row locking (`app/routers/reservations.py`):** Reservations acquire `SELECT ... FOR UPDATE` locks on `donation_matches`, `needs`, and `donations`, enforcing partial fulfillment and `quantity_reserved + quantity_fulfilled <= quantity_available`.
- **TTL expiry reclamation:** Reservations record `expires_at` (`RESERVATION_TTL_HOURS`). `release_expired_reservations()` runs on admin sweep (`POST /api/reservations/sweep-expired`) and lazily during match generation to return stranded unshipped inventory to the active pool.

### 4. Evidence-backed distribution FSM & verified impact ledger
- **Distribution transitions (`app/routers/distributions.py`):** Explicit state machine (`reserved -> in_transit -> delivered_pending_confirmation -> received -> verified`, plus `cancelled` and `rejected`) with immutable `distribution_transitions`, Cloudinary evidence review, and `audit_events`.
- **Verified impact ledger (`app/services/impact.py`, `GET /api/impact/summary`):** Strictly separates `listed_units`, `reserved_units`, `in_transit_units`, `received_unverified_units`, `verified_delivered_units`, and `released_expired_units` at school/platform aggregate level with zero student PII. Shipped items never count as verified deliveries.

## Connection strategy

- Use Neon's pooled connection string (`DATABASE_URL`) for FastAPI runtime traffic.
- Use Neon's direct connection string (`DIRECT_DATABASE_URL`) for Alembic migrations.
- Keep `DATABASE_URL`, `DIRECT_DATABASE_URL`, `GROQ_API_KEY`, and `CLOUDINARY_*` strictly in backend-only environment variables (`sslmode=require`, `channel_binding=require`).
