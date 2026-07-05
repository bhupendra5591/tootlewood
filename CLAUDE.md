# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

This file tells Claude how to work in this repo. For *what* to build, see `spec.md` — that's the source of truth for schemas, DB DDL, API contracts, and phase acceptance criteria. This file is behavioral: conventions, constraints, and what needs a human before proceeding.

## Current repo state (read this first)

The Phase 0 skeleton described in "Folder structure" below now exists and the full pipeline runs end-to-end (`pytest -v` — 36 tests green), but large parts of it are deliberately thin placeholders, not finished features. Before building on any of these, check whether it's real or a stub:

- **Kids mode is descoped from this MVP build entirely (human decision).** There is no `Audience` enum, no `KIDS_SAFETY` pipeline stage, and no `kids_safety_agent` — they were removed, not stubbed. This is a deliberate deviation from `spec.md` §1 (which lists a Kids Safety Agent stage) and `architecture.md` (which treats kids mode as MVP-included) — those docs describe the original vision, not the current build. Non-negotiable #4 below (kids mode fails closed) currently has nothing to apply to; treat it as forward guidance for if/when kids mode is reintroduced, not a description of live code. The `generations.audience` DB column still exists (`spec.md` §3 DDL, defaults `'general'`) as an unused seam — the application never writes anything else to it.
- **Moderation is keyword-only.** `agents/moderation_agent` and `agents/prompt_safety_agent` implement the deterministic keyword-blocklist layer with small starter corpora. The LLM-classifier and semantic-similarity layers (architecture.md §4.1) are stubbed functions returning no hits — they don't exist yet. Do not treat the current `tests/safety/` suite as satisfying spec.md §5's adversarial-safety-suite acceptance criterion; it only exercises the one implemented layer.
- **Story/Scene Planner agents are template placeholders, not LLM calls.** `story_agent` naively splits the prompt into sentences; no free-tier LLM provider has been chosen yet — that's an open decision.
- **Video adapter returns one clip per scene, not one final video.** `services/video-adapter/stock_assembly_adapter.py` really calls the Pexels API and picks a clip per scene, gated by quality_score into the existing QUALITY_CHECK/RENDER_FALLBACK nodes. Multi-scene concatenation into a single playable file, and the storyboard-fallback image itself, are not implemented — spec.md §5's "produces a complete, playable video end-to-end" criterion isn't met yet. Falls back to `stub_adapter.py` when `PEXELS_API_KEY` isn't set.
- **No login/signup endpoint exists.** spec.md §4's API surface never defined one; `apps/api/app/auth.py` only has JWT verification + a `create_access_token` helper for seeding tokens manually. The web app's "API token (dev)" field is a placeholder for this gap, not a real auth flow.
- **`csam_report_queue` exists (migration `cc05c74eb7b8`) with `REVOKE ALL ... FROM PUBLIC`,** created with explicit human confirmation. Retention period and the real access-control/reporting workflow are still TBD with counsel (architecture.md §9.1) — don't build on top of this table assuming that's settled.
- `rules.md`, `/skills`, and `/agents` (subagent definitions, not the pipeline-stage `agents/` folder) mentioned later in this file still don't exist.

## Project in one paragraph

Tootlewood is an AI video generation platform: text prompt in, short video out, with enterprise-grade safety moderation. MVP is scoped to a 4-stage agent pipeline (kids mode deferred — see "Current repo state" above), a $0-cash-cost video adapter (stock footage + programmatic assembly), and deterministic zero-tolerance moderation. Full architecture rationale lives in `architecture.md`; this file and `spec.md` are the operational layer on top of it — both describe the original full vision including kids mode, which this build has intentionally descoped.

## Non-negotiables — always enforce, never relax without explicit human sign-off

1. **MVP cash cost = $0.** Never add a paid API call (video generation, LLM inference beyond free tiers, cloud GPU rental) to a code path that runs without an explicit human approval step. See `rules.md`.
2. **Zero-tolerance content categories (sexual, violent, horror) are a deterministic BLOCK for every user, every audience.** These categories may only resolve to `PASS` or `BLOCKED` in code — `FLAGGED` is not a legal value for them. This is enforced structurally in `packages/shared_types/pipeline.py` (see `ModerationVerdict`) and mechanically by a pre-commit hook — do not work around either.
3. **No rewrite-suggestion / "did you mean" path on zero-tolerance BLOCKED responses.** Rewriting is only offered for non-zero-tolerance `FLAGGED` content. Offering a rewrite on a zero-tolerance block creates an adversarial probing loop.
4. **Kids mode fails closed (when it exists).** Kids mode is currently descoped from the MVP build (see "Current repo state" above) — this rule has no live code to apply to right now. If/when kids mode is reintroduced, any ambiguous verdict under `audience: kids` must resolve to `BLOCKED`, never `FLAGGED`.

## Tech stack (pinned — don't substitute without discussion)

- Backend: Python, FastAPI, LangGraph (not CrewAI — see architecture doc §2 for why), Celery + Redis
- DB: PostgreSQL (Docker for local/MVP; SQLite acceptable only for throwaway local experiments, never for anything touching `pipeline_trace` or `csam_report_queue`)
- Storage: MinIO (S3-compatible, local/free) for MVP; do not wire a paid S3 bucket without approval
- Frontend: Next.js, React, TypeScript, TailwindCSS
- CI: GitHub Actions (free tier)

## Schema contract — the thing every agent must respect

Every pipeline stage communicates via `StageResult` (defined in `packages/shared_types/pipeline.py`, detailed in `spec.md` §2). Do not add ad-hoc dict payloads between stages — extend `StageResult.output` or add a new typed field instead. This is what keeps agents independently replaceable.

## Folder structure

```
/apps/web              # Next.js
/apps/api              # FastAPI gateway
/services/orchestrator # Celery worker running the LangGraph pipeline
/services/video-adapter # provider abstraction — stock-assembly adapter is the MVP implementation
/agents/*_agent         # one folder per pipeline stage agent
/packages/shared_types  # StageResult, ModerationReason, enums — the contract
/packages/config        # env-based config, no hardcoded secrets
/infrastructure/docker  # docker-compose.yml
/docs                   # architecture.md, this repo's design history
```

## Common commands

```
docker compose -f infrastructure/docker/docker-compose.yml up   # bring up full local stack (Postgres, Redis, MinIO, API, worker, web)
pytest tests/safety/ -v                    # run the adversarial moderation test suite — must pass before merging changes to prompt_safety_agent or moderation_agent
(cd apps/api && alembic upgrade head)      # run DB migrations — alembic.ini/migrations/ live under apps/api
pytest -v                                  # full test suite, run from repo root
```

## Always ask before

- Adding any dependency that calls a paid API or service
- Modifying the `ModerationVerdict` enum or the zero-tolerance category list
- Touching `csam_report_queue` (schema, migrations, or reads) — see `spec.md` §3 (access control) and `architecture.md` §9.1 (legal rationale)
- Changing kids-mode fail-closed behavior
- Adding a new top-level folder outside the structure above

## Where to look next

- `spec.md` — schemas, DB DDL, API contracts, phase acceptance criteria
- `rules.md` — hard constraints enforced mechanically (hooks + code review)
- `/skills` — how-to guides for recurring tasks (adding a pipeline stage, adding an adversarial test case, etc.)
- `/agents` — subagent definitions for delegated work (pipeline scaffolding, red-teaming, compliance review, cost review)
- `architecture.md` — full architecture doc with rationale, tradeoffs, and the legal/compliance section (§9)
