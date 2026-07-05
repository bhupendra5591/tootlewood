# Tootlewood

An AI video generation platform: a text prompt goes in, a short video comes out, gated by a
content-moderation pipeline where the safety-critical decisions are enforced in the type system,
not just in application logic.

The interesting engineering problem here isn't "call an AI API" — it's building a pipeline where
a class of moderation outcomes (sexual, violent, and horror content) is **structurally impossible**
to leave ambiguous, regardless of which detection layer flags it or what bugs get introduced later
downstream. That constraint shaped most of the architecture described below.

## What it does

1. A user submits a text prompt.
2. The prompt is screened for jailbreak attempts and disallowed content **before** anything is
   generated.
3. It's expanded into a short story with a handful of scenes.
4. Each scene is turned into a search query against a stock-video API, so the output is real,
   professionally shot footage rather than a diffusion model's guess — the trade being production
   quality for creative control.
5. Every rendered scene is scored for quality; anything below threshold is flagged for fallback
   rather than shipped silently.
6. The full assembled story is moderated again, post-generation, since a scene-by-scene prompt
   check can't catch what only emerges once the pieces are put together.
7. The job's outcome (`complete` / `blocked` / `flagged`) and every intermediate decision are
   persisted to a queryable audit trail.

## Architecture

```
 Next.js Studio UI
        │  REST + WebSocket
        ▼
 FastAPI Gateway ── JWT auth, rate limiting, idempotency keys
        │  enqueues job
        ▼
 Redis  ──────────▶  Celery Worker
                          │  runs a LangGraph state machine
                          ▼
        Prompt Safety ──▶ Story ──▶ Scene Planning ──▶ Video Generation
                                                              │
                                                              ▼
                                                      Quality Check ──▶ Render Fallback
                                                              │
                                                              ▼
                                                        Moderation ──▶ Export
        │                                                                  │
        ▼                                                                  ▼
   PostgreSQL  (generations, scenes, pipeline_trace — full decision audit trail)
```

Each pipeline stage is a small, independently testable Python module that consumes and produces a
single shared type (`StageResult`) — the schema every stage agrees on, so any stage can be swapped
(a different LLM, a different video provider, a smarter moderation model) without the graph or the
stages around it changing.

## Engineering decisions worth calling out

**Zero-tolerance moderation is a type-level guarantee, not a code review convention.**
`ModerationVerdict` is a three-state enum (`PASS` / `FLAGGED` / `BLOCKED`), but for a defined set of
zero-tolerance content categories, `FLAGGED` is not a value the system can produce — a Pydantic
model validator rejects it at construction time if any zero-tolerance category is present in the
result's reasons. This means a future bug in a detection agent that tries to "flag for review"
something that should be a hard block fails loudly at the object-creation boundary, not silently
in production. There's a parametrized test asserting this for every zero-tolerance category, plus
an adversarial prompt suite that exercises the real detection code, not just the validator in
isolation.

**Rejections are deliberately uninformative.** For zero-tolerance blocks, the API returns a flat,
identical message regardless of which filter tripped or how close the input came to passing, and
no rewrite suggestion is ever offered. This is enforced twice — once in the response-shaping layer
regardless of what the pipeline wrote to the database, and again by gating the detailed trace
endpoint so a user can't just query their own blocked job to reverse-engineer the filter. Both are
there specifically to close an adversarial-probing loop: a system that explains *why* it blocked
something, or hints at how close a variant would get, teaches an attacker how to iterate past it.

**A stage graph, not a chain of function calls.** The pipeline is a LangGraph state machine with
conditional edges — a low-quality render routes to a fallback node, a blocked verdict short-circuits
straight to export, a flagged (ambiguous) verdict takes a different path than a clean pass. Modeling
this as an explicit graph rather than nested if/else keeps the control flow legible as more
conditional stages get added, and makes the routing logic itself unit-testable independent of any
individual stage's implementation.

**Quality gating over silent degradation.** Rather than trust a video-generation call to always
produce something usable, every generated scene gets a quality score and a threshold check; a
render that scores too low is explicitly routed to a fallback path rather than shipped as-is. The
principle: a visible fallback is better than a silently bad result.

**Every decision is reconstructable after the fact.** Each pipeline stage's outcome — verdict,
confidence, structured reasons with a stable category code and the specific evidence that triggered
it, model version, and retry count — is persisted to an append-only trace table keyed by a single
trace ID threaded through the whole job. If a moderation call produces a false positive, there's a
complete, queryable record of exactly what fired and why, not just a final status.

**Cost-and-honesty-first scoping.** The video adapter searches and selects real stock footage
instead of generating pixels from a diffusion model, which is the only way to get production-quality
output at zero marginal cost — and that trade-off is written down, not left implicit. More broadly,
this project tracks what's a real implementation versus a placeholder explicitly (see "Current
status" below) rather than letting scaffolding quietly pass as done.

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| Pipeline orchestration | [LangGraph](https://github.com/langchain-ai/langgraph) | The pipeline is a state graph with real conditional branches (quality fallback, moderation short-circuit), not agents negotiating — an explicit graph is a more honest model of the control flow than a role-based agent framework. |
| Async job execution | Celery + Redis | Decouples request handling from a multi-stage pipeline that can take several seconds; a job survives the API process restarting. |
| API | FastAPI | Async-native, typed request/response models, and a dependency-injection system that made JWT auth and pooled DB access straightforward. |
| Database | PostgreSQL + raw asyncpg | The schema (and its audit-trail requirements — JSONB reason arrays, GIN-indexed queries over them) is simple and stable enough that an ORM would add indirection without buying much. |
| Video sourcing | [Pexels API](https://www.pexels.com/api/) | Free-tier, royalty-free stock footage — real production quality without a per-render generation cost. |
| Frontend | Next.js (App Router) + TypeScript + TailwindCSS | Server-rendered by default, typed end-to-end against the API's response shapes. |
| Schema validation | Pydantic v2 | Model validators are where the zero-tolerance guarantee above actually lives — this is the enforcement mechanism, not just request parsing. |

## Project structure

```
apps/
  api/            FastAPI gateway — auth, rate limiting, request validation, DB access
  web/             Next.js frontend — prompt submission, status polling, result playback
services/
  orchestrator/    Celery worker running the LangGraph pipeline
  video-adapter/   Video-provider abstraction (Pexels-backed adapter + a stub for offline dev)
agents/
  prompt_safety_agent/    Pre-generation jailbreak + zero-tolerance keyword screening
  story_agent/            Prompt → structured scene breakdown
  scene_planner_agent/    Scene text → provider-agnostic video generation spec
  moderation_agent/       Post-generation content moderation
packages/
  shared_types/    The StageResult/ModerationVerdict contract every stage and service imports
  config/          Centralized, env-based settings (no hardcoded secrets)
tests/
  unit/            Contract, pipeline-graph, and API-layer tests
  safety/          Adversarial prompt corpus exercised against the real moderation agents
```

## Getting started

**Requirements:** Python 3.11+, Node 20+, PostgreSQL, Redis.

```bash
# 1. Configure environment
cp .env.example .env   # fill in DATABASE_URL at minimum; PEXELS_API_KEY is optional
                        # (falls back to a stub adapter that returns placeholder URLs)

# 2. Database
cd apps/api && alembic upgrade head && cd ../..

# 3. Backend (run each in its own terminal)
pip install -r apps/api/requirements.txt -r services/orchestrator/requirements.txt
(cd apps/api && uvicorn main:app --reload)
(cd services/orchestrator && celery -A celery_app.celery_app worker --loglevel=INFO)
# ^ add --pool=solo on Windows, where Celery's default prefork pool isn't supported

# 4. Frontend
cd apps/web && npm install && npm run dev
```

Or bring up the full stack (Postgres, Redis, API, worker, web) in one shot:

```bash
docker compose -f infrastructure/docker/docker-compose.yml up
```

## Testing

```bash
pytest -v                    # full suite
pytest tests/safety/ -v      # adversarial moderation corpus only
```

The suite covers the moderation contract (zero-tolerance enforcement, unknown-code rejection), the
full pipeline graph end-to-end (benign completion, zero-tolerance block, ambiguous-verdict handling),
the API's response-shaping rules, and the video adapter's quality-scoring logic — all without
needing a live database or network access, aside from the adversarial suite which exercises the
real (currently keyword-based) detection code.

## Current status

This is an actively evolving MVP, not a finished product. The pipeline runs end-to-end and the
zero-tolerance moderation *contract* described above is fully enforced, but a few pieces are
deliberately incomplete rather than silently faked:

- **Detection is keyword-based today.** An LLM-classification layer and a semantic-similarity
  layer (to catch paraphrases and workarounds a keyword list would miss) are designed into the
  architecture but not yet implemented.
- **Video output is one clip per scene, not one assembled video.** Concatenating scenes into a
  single playable file, and rendering an actual fallback frame for low-quality scenes, are the
  next pieces of the video pipeline.
- **There's no self-serve signup flow yet.** Auth is JWT-based, but token issuance is currently a
  manual/internal step rather than a public endpoint.
- **Kids-mode content policy is deferred**, not implemented — the MVP currently ships one
  moderation policy for all users rather than a stricter, audience-aware variant.
