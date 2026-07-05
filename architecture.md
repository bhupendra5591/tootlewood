# AI Video Generation Platform — MVP Architecture Design Doc

**Status:** Draft v3
**Scope:** MVP (weeks, not months) — designed to extend cleanly toward the full enterprise vision
**Author context:** Enterprise Data Architect → Agentic AI Architect transition portfolio project

**Non-negotiables (v2):** high-quality video; zero sexual, violent, or horrifying content (deterministic block, all audiences); MVP cash cost = $0.

**v2 changelog:** hardened moderation to deterministic-block for all non-negotiable categories (not just kids mode); added a $0-cost video quality strategy with an honest tradeoff assessment; upgraded `StageResult.reasons` to structured objects; added `quality_score`, `QUALITY_CHECK`, and `RENDER_FALLBACK` to the pipeline; added idempotency keys and asset versioning to the schema; added an adversarial safety test suite as a Phase 0 (not Phase 2) requirement.

**v3 changelog:** added §9 Legal & Compliance Considerations — CSAM reporting (NCMEC) and children's privacy (COPPA) flagged as pre-build architectural blockers, not deferrable Phase 2 items; added real-person/likeness detection as a moderation category; reclassified watermarking as a compliance requirement in addition to a security feature; added stock-footage licensing, third-party AI provider terms, AI-output copyright ownership, DMCA safe harbor, GDPR/CCPA, and ToS/AUP as tracked (non-blocking) items. **Not legal advice — consult counsel, especially for §9.1 and §9.2.**

---

## 1. Why This Is Scoped the Way It Is

The full vision (multi-agent pipeline with 10 agents, 5 video providers, kids-mode with 4 age buckets, full DevOps/K8s/Terraform, Stripe billing, admin+parent+moderation dashboards) is a multi-quarter build for a funded team. An MVP that tries to touch all of it produces shallow stubs everywhere and a working demo nowhere — which is the opposite of what a portfolio or a real launch needs.

**MVP design principle:** narrow the surface area, keep the *seams* (interfaces) where the full system would extend. This is the same discipline you already used in ETL architecture — build the pipeline contract first, swap adapters later.

**What's cut from v1 and why:**

| Full Vision | MVP Decision | Reason |
|---|---|---|
| 5 video providers (OpenAI, Runway, Veo, Kling, Stability) | 1 provider behind an adapter interface | Prove the abstraction works; adding provider #2 later validates it cheaply |
| 10-agent pipeline | 5-agent pipeline (Prompt Safety → Story → Scene → Moderation → Kids Safety) | Character-consistency and multi-scene QA agents are real complexity, not MVP-critical |
| 4 kids age buckets + parent dashboard + human review queue | Single binary "kids mode" flag with a stricter rule set | Prove the *concept* of differential policy enforcement; buckets are a data model change, not an architecture change |
| Full K8s + Terraform + multi-region | Docker Compose, single region, one Postgres instance | You're not running production traffic yet; premature infra is wasted effort |
| Stripe billing, admin portal, notification service | Deferred entirely | Zero bearing on whether the core AI pipeline works |
| Frame-level + audio-level moderation scanning | Text-level moderation only (prompt + generated script/subtitles) | Frame/audio scanning requires a model integration decision that's independent of pipeline architecture |

Everything cut is called out below as a **Phase 2 extension point** — the interfaces are shaped so none of it requires a rewrite.

---

## 2. System Overview

```
                        ┌─────────────────────┐
                        │   Next.js Web App    │
                        │  (Studio + Status)   │
                        └──────────┬───────────┘
                                   │ REST + WebSocket
                        ┌──────────▼───────────┐
                        │   FastAPI Gateway     │
                        │  (auth, validation)   │
                        └──────────┬───────────┘
                                   │ enqueues job
                        ┌──────────▼───────────┐
                        │   Redis Queue         │
                        └──────────┬───────────┘
                                   │
                        ┌──────────▼───────────┐
                        │  Orchestrator Worker  │
                        │  (Celery task)        │
                        └──────────┬───────────┘
                                   │ runs pipeline
        ┌──────────────────────────────────────────────────┐
        │              Agent Pipeline (LangGraph)            │
        │                                                    │
        │  Prompt Safety → Story → Scene Planner →           │
        │  Video Gen (provider adapter) → Moderation →       │
        │  Kids Safety (conditional) → Export                │
        └──────────────────────────────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    │                              │
            ┌───────▼───────┐            ┌────────▼────────┐
            │   PostgreSQL   │            │  S3-compatible   │
            │ (jobs, logs,   │            │  storage         │
            │  moderation)   │            │  (video assets)  │
            └────────────────┘            └──────────────────┘
```

**Why Celery + Redis over Temporal for MVP:** Temporal is the better long-term choice for durable, resumable multi-step agent workflows with strong retry semantics — that's a legitimate Phase 2 upgrade once pipeline complexity grows. For MVP, Celery + Redis is faster to stand up, has less operational overhead, and the job-state model (status enum in Postgres + Redis for queueing) can migrate to Temporal later without changing the agent contracts, since agents communicate via the same structured schemas either way.

**Why LangGraph over CrewAI:** LangGraph's explicit state graph maps directly onto the linear-with-conditional-branch pipeline you need (kids-safety branch is conditional on an audience flag). CrewAI's role-based abstraction adds conceptual overhead for a pipeline that isn't really "agents negotiating," it's "stages with structured handoffs." This is worth stating explicitly in interviews — it's an architecture decision, not a default.

---

## 3. Agent Pipeline Design (MVP: 5 Agents)

### 3.1 Pipeline Flow

```
UserPromptRequest
   │
   ▼
[1] Prompt Safety Agent
   │  - jailbreak/injection detection
   │  - blocks disallowed categories pre-generation
   │  - rewrites borderline prompts (bounded, logged)
   │
   ▼ (PromptSafetyResult)
[2] Story Agent
   │  - expands prompt into structured scene list
   │  - outputs: title, synopsis, scenes[] (each with description, duration, dialogue)
   │
   ▼ (StoryPlan)
[3] Scene Planner Agent
   │  - converts each scene into a provider-agnostic VideoGenSpec
   │  - camera direction, duration, aspect ratio, style tags
   │
   ▼ (VideoGenSpec[])
[4] Video Generation Adapter (not an "agent" — a service call)
   │  - calls the active provider adapter (v2: $0-cost local adapter, see §4.4)
   │  - returns raw asset URIs
   │
   ▼ (GeneratedAssets)
[4.5] Quality Check (NEW v2 — not an agent, a deterministic gate)
   │  - scores rendered output against a minimum quality_score threshold
   │  - below threshold → RENDER_FALLBACK (stock/storyboard substitute), not silent failure
   │
   ▼ (GeneratedAssets, quality-gated)
[5] Moderation Agent
   │  - scans Story text + subtitles/dialogue text
   │  - semantic similarity filter (embedding search) catches paraphrases of banned content, not just keyword matches
   │  - confidence-scored categories (violence, hate, sexual, self-harm, etc.)
   │  - zero-tolerance categories: PASS or BLOCK only, never FLAGGED (see §3.2)
   │  - non-zero-tolerance categories: PASS / FLAGGED / BLOCKED
   │
   ▼ (if audience == KIDS) 
[6] Kids Safety Agent
   │  - stricter rule set layered on top of Moderation Agent output
   │  - re-checks against kids-specific blocklist
   │  - BLOCK / PASS (no "flag for review" ambiguity — kids mode fails closed)
   │
   ▼
Export Service → status: COMPLETE | BLOCKED | FLAGGED
```

### 3.2 Structured Schema Contract

Every agent communicates via a single versioned schema so agents are independently replaceable (this is the seam that lets you swap Story Agent's model provider, or add the Character Consistency Agent later, without touching anything downstream):

```python
# packages/shared_types/pipeline.py
from pydantic import BaseModel
from enum import Enum
from typing import Optional

class Audience(str, Enum):
    GENERAL = "general"
    KIDS = "kids"

class ModerationVerdict(str, Enum):
    PASS = "pass"
    FLAGGED = "flagged"      # only valid for non-zero-tolerance categories
    BLOCKED = "blocked"      # zero-tolerance categories can ONLY resolve here, never FLAGGED

class PipelineStage(str, Enum):
    PROMPT_SAFETY = "prompt_safety"
    STORY = "story"
    SCENE_PLANNING = "scene_planning"
    VIDEO_GENERATION = "video_generation"
    QUALITY_CHECK = "quality_check"        # NEW v2 — gates render quality before moderation
    MODERATION = "moderation"
    KIDS_SAFETY = "kids_safety"
    RENDER_FALLBACK = "render_fallback"    # NEW v2 — stock/storyboard fallback path
    EXPORT = "export"

class ModerationReason(BaseModel):
    """Structured, machine-readable audit reason — replaces plain strings (v2)."""
    code: str                    # e.g. "VIOLENCE_KEYWORD_MATCH", "SEMANTIC_SIMILARITY_HIT"
    message: str                 # human-readable, safe to show in support tooling
    evidence: Optional[str] = None  # matched span/keyword, embedding similarity score, etc.

class StageResult(BaseModel):
    stage: PipelineStage
    job_id: str
    success: bool
    verdict: Optional[ModerationVerdict] = None
    confidence: Optional[float] = None       # 0.0-1.0, moderation confidence
    quality_score: Optional[float] = None    # NEW v2 — 0.0-1.0, used by QUALITY_CHECK/RENDER_FALLBACK
    reasons: list[ModerationReason] = []     # structured — required, not optional
    output: dict                             # stage-specific payload
    trace_id: str                            # ties back to execution trace log
    model_version: Optional[str] = None      # NEW v2 — for reproducibility
    seed: Optional[int] = None               # NEW v2 — deterministic re-render support
    retry_count: int = 0
```

**Zero-tolerance rule, made structural, not just policy:** `ModerationVerdict.FLAGGED` is only a legal value for non-zero-tolerance categories. For sexual content, child exploitation, extreme violence/gore, and self-harm instruction, the classifier is only ever allowed to emit `PASS` or `BLOCKED` — there is no ambiguous middle state to accidentally let something through. This should be enforced in code (a validator that rejects `FLAGGED` for those category codes), not just documented as a convention.

**Why structured reasons over plain strings:** `code` gives you a stable key to count/aggregate for metrics ("how many BLOCKED this week were `VIOLENCE_KEYWORD_MATCH` vs `SEMANTIC_SIMILARITY_HIT`"); `message` is what a support agent shows a confused user; `evidence` is what an engineer uses to debug a false positive. One string field can't serve all three audiences at once.

**Why `model_version`/`seed` matter even at MVP scale:** without them, a moderation false-positive you can't reproduce is a dead end. Capturing these costs nothing at generation time and is the difference between "we can debug this" and "we can't."

### 3.3 Retry & Trace Policy (MVP version)

- Each stage gets **2 retries** with exponential backoff (1s, 4s) before marking the job `FAILED`
- Every `StageResult` is persisted to `moderation_logs` / `pipeline_trace` tables — this *is* your observability for MVP; distributed tracing (OpenTelemetry) is a Phase 2 addition once you have real latency problems to diagnose
- `trace_id` is a single UUID generated at job creation and threaded through every stage — lets you reconstruct the full decision path for any job from Postgres alone

**Phase 2 extension points (no rewrite needed):**
- Add Character Consistency Agent between Scene Planner and Video Generation — same schema contract, new enum value
- Add frame-level/audio moderation as additional `StageResult` producers feeding the same Moderation Agent aggregation logic
- Swap Celery for Temporal — `StageResult` persistence model is workflow-engine-agnostic

---

## 4. Safety & Moderation Design

### 4.1 MVP Moderation Scope

Text-level moderation only, applied at two points:
1. **Pre-generation:** the raw user prompt (Prompt Safety Agent)
2. **Post-generation:** the generated story/scene text and any dialogue/subtitle text (Moderation Agent)

Categories checked (subset of the full list — chosen because they're detectable from text with an LLM-based classifier without needing frame/audio models):
- Sexual content / child exploitation (**zero-tolerance** — deterministic BLOCK, applies to every job regardless of audience)
- Violence / gore, horror/frightening imagery (**zero-tolerance per your non-negotiables** — deterministic BLOCK, all audiences, not just kids mode)
- Hate speech / extremism
- Self-harm
- Illegal activity instructions

**v2 change:** the original draft only fully hardened violence/horror for kids mode. Given your stated non-negotiable ("no sexual, violent, or horrifying content" — full stop, not "for kids"), sexual content, violence, and horror are now zero-tolerance for **every** job, general audience included. Kids mode adds its own *additional* categories (toxic language, bullying, gambling, addictive mechanics) on top of this shared zero-tolerance base — it doesn't relax anything the base already blocks.

**Detection approach (v2 hardening):**
- Deterministic regex/keyword blocklist runs first — cheap, fast, catches the obvious cases with zero model cost
- LLM classifier catches what keyword matching misses (context, intent)
- **Semantic similarity filter (embedding search):** maintain a small embedding index of known-bad phrasings; compare incoming prompt/output embeddings against it to catch paraphrases and workarounds that dodge exact-keyword and even LLM-classifier detection. This is genuinely cheap to run locally (open-source embedding models are lightweight compared to generation models) and closes a real gap that keyword + LLM-classifier alone leaves open.
- Any one of the three layers returning a zero-tolerance match → `BLOCKED`. Layers OR together for zero-tolerance categories; they don't need to agree.

**Rejection UX — with a deliberate limit:** for non-zero-tolerance FLAGGED content, offer the user a rewritten, compliant alternative ("prompt rewriting for borderline content," already in v1 scope). **For zero-tolerance BLOCKED content, do not offer a rewrite suggestion.** An iterative "try again with this tweak" loop against a zero-tolerance filter is exactly the shape of an adversarial probing attack — the rejection should be flat and final: "This request can't be processed" with no hint about what specifically tripped the filter or how close it came to passing.

### 4.2 Adversarial Safety Test Suite (moved to Phase 0)

The original doc listed prompt-injection/moderation red-team tests under general Phase 5 testing. Given the zero-tolerance non-negotiable, this needs to exist **before** the pipeline ships, not after:
- A maintained corpus of adversarial prompts (direct requests, paraphrases, encoding tricks, roleplay framings) targeting each zero-tolerance category
- Runs in CI on every commit to Prompt Safety Agent, Moderation Agent, or the semantic filter's embedding index
- A failing adversarial test blocks merge — treat it the same severity as a failing unit test, not a nice-to-have

### 4.3 Kids Mode (unchanged from v1, layered on top of the now-universal base)

Single `audience: kids` boolean for MVP (full age-bucket model deferred to Phase 2). Fails closed: any ambiguous verdict → `BLOCKED`. Adds toxic language, bullying, gambling, and addictive-mechanics checks on top of the shared zero-tolerance base described above.

### 4.4 Video Quality Strategy at $0 Cash Cost

Your two other non-negotiables — high-quality video and $0 cash cost — are in real tension, and it's worth naming that plainly rather than papering over it: **fully AI-generated, cinematic-fidelity video with zero cash spend is not realistically achievable.** Commercial video-generation APIs cost money per render; running equivalent open-source diffusion models locally requires either a capable GPU (a real hardware cost, even if not a per-render cash cost) or CPU rendering slow enough (minutes per few seconds of footage) to make iteration painful. Anyone recommending "just run it locally for free" without flagging this is skipping the actual engineering tradeoff.

**MVP default — stock footage + programmatic assembly:** the Scene Planner's `VideoGenSpec` (description, duration, style tags, camera direction) is used to *search and select* royalty-free stock clips (Pexels/Pixabay APIs, both free) rather than generate pixels from scratch, then assemble them programmatically (cuts, simple transitions, text/subtitle overlay) to match the scene sequence. This is genuinely $0 in cash, fast enough for real iteration, and produces a polished result — because the underlying footage is professionally shot, not because it looks "AI-generated." This is the honest way to hit "high-quality" and "$0" simultaneously for an MVP demo: the win comes from *good source material assembled well*, not from generation fidelity.

**Optional Phase 1 upgrade path (still $0 cash, more dev time, hardware-dependent):**
- Local diffusion/image-animation models — genuinely useful *if* the developer has a GPU with adequate VRAM; treat as opportunistic, not load-bearing for MVP
- Blender procedural templates for simple, consistent 2D/3D scenes — real dev-time investment (building rigs/templates), reasonable for stylized content, not for photorealistic cinematic output
- Both feed the same `video-adapter` interface as a second local adapter implementation — the provider abstraction from §2 already supports this without redesign

**Quality gating and fallback (new `QUALITY_CHECK`/`RENDER_FALLBACK` stages, §3.2):** if a rendered scene scores below a minimum `quality_score` threshold, don't ship a bad render silently — fall back to a polished static storyboard frame with animated transitions/Ken-Burns pan for that scene rather than a low-quality video clip. A good still image beats a bad video clip for perceived quality.

**Cost-zero infrastructure (all free-tier, no cash outlay):** Docker Compose for all services locally; Postgres-in-Docker (or SQLite for a single-developer demo); MinIO as S3-compatible local storage; GitHub Actions free tier for CI including the adversarial safety suite. This list is accurate and worth keeping as-is from the original recommendation.

**The tradeoff to state explicitly, in writing, to whoever you're presenting this to:** zero cash cost is achieved by substituting engineering time — building the stock-assembly pipeline, tuning the semantic safety filter, maintaining the adversarial test corpus — for the cash you'd otherwise spend on commercial APIs. That's a legitimate MVP strategy, but it's not actually free; it's a different currency.

---

## 5. Database Schema (MVP)

```sql
-- Core entity: one row per user-submitted generation request
CREATE TABLE generations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    idempotency_key TEXT NOT NULL,             -- NEW v2: prevents accidental re-spend/dup renders on retry
    prompt_raw      TEXT NOT NULL,
    prompt_rewritten TEXT,                    -- if Prompt Safety Agent rewrote it (never set for zero-tolerance blocks)
    audience        TEXT NOT NULL DEFAULT 'general', -- 'general' | 'kids'
    status          TEXT NOT NULL DEFAULT 'queued',  -- queued|processing|complete|blocked|flagged|failed
    trace_id        UUID NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, idempotency_key)
);

CREATE TABLE scenes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    generation_id   UUID NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
    scene_order     INT NOT NULL,
    description     TEXT NOT NULL,
    duration_seconds INT NOT NULL,
    dialogue        TEXT,
    asset_url       TEXT,                      -- S3/MinIO URI once rendered
    asset_version   INT NOT NULL DEFAULT 1,     -- NEW v2: increments on re-render (raw + final kept)
    quality_score   NUMERIC(3,2),               -- NEW v2: from QUALITY_CHECK stage
    render_source   TEXT,                       -- NEW v2: 'stock_assembly' | 'local_diffusion' | 'blender' | 'storyboard_fallback'
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pipeline_trace (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    generation_id   UUID NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
    trace_id        UUID NOT NULL,
    stage           TEXT NOT NULL,
    success         BOOLEAN NOT NULL,
    verdict         TEXT,                       -- pass|flagged|blocked, nullable for non-moderation stages
    confidence      NUMERIC(3,2),
    reasons         JSONB NOT NULL DEFAULT '[]', -- NEW v2: array of {code, message, evidence} objects, not plain strings
    model_version   TEXT,                        -- NEW v2: reproducibility
    seed            INT,                         -- NEW v2: reproducibility
    retry_count     INT NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    role            TEXT NOT NULL DEFAULT 'user',  -- user|admin (RBAC seed — full RBAC is Phase 2)
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes
CREATE INDEX idx_generations_user_id ON generations(user_id);
CREATE INDEX idx_generations_status ON generations(status);
CREATE INDEX idx_pipeline_trace_generation_id ON pipeline_trace(generation_id);
CREATE INDEX idx_scenes_generation_id ON scenes(generation_id);
CREATE INDEX idx_pipeline_trace_reasons_gin ON pipeline_trace USING GIN (reasons); -- NEW v2: query by reason code
```

**Deferred tables (Phase 2):** `subscriptions`, `kids_safety_reviews` (human review queue), `assets` (separate from scenes, for multi-format exports), `rendering_jobs` (if you split rendering into its own queue), `api_usage`, `billing`, `notifications`. None of these block the MVP pipeline — they're additive.

---

## 6. API Surface (MVP)

```
POST   /api/v1/generations              # submit prompt, returns generation_id
GET    /api/v1/generations/{id}         # poll status
GET    /api/v1/generations/{id}/trace   # explainable moderation log for that job (structured reasons, v2)
WS     /api/v1/generations/{id}/stream  # realtime status updates
GET    /api/v1/generations              # list user's generations
```

**Rejection response shape (v2):** for zero-tolerance BLOCKED jobs, the API returns a flat, non-specific rejection (`"This request can't be processed"`) with no `prompt_rewritten` field and no rewrite suggestion — deliberately withholding detail on which filter tripped or how close it came, per §4.1. For non-zero-tolerance FLAGGED content, the response can include the rewritten alternative and an explanation, since there's no adversarial-probing risk in that path.

Deferred: subtitle management endpoints, parent dashboard endpoints, admin moderation dashboard endpoints, asset retrieval with signed URLs (add once S3/MinIO integration is live).

---

## 7. Folder Structure (MVP)

```
/apps
  /web                  # Next.js — prompt input, status view, basic result player
  /api                  # FastAPI — gateway, validation, job creation
/services
  /orchestrator         # Celery worker running the LangGraph pipeline
  /video-adapter         # provider abstraction (single provider wired for MVP)
/agents
  /prompt_safety_agent
  /story_agent
  /scene_planner_agent
  /moderation_agent
  /kids_safety_agent
/packages
  /shared_types          # Pydantic schemas — the contract described in §3.2
  /config                # env-based config, no hardcoded secrets
/infrastructure
  /docker                # docker-compose.yml for local + MVP deploy
```

**Deferred:** `/services/auth-service` (use a simple JWT middleware in `/apps/api` for MVP, extract to its own service when you have a second consumer of auth), `/services/subtitle-service`, `/services/audio-service`, `/services/notification-service`, `/packages/ui-components`, `/packages/ai-adapters` (folded into `/services/video-adapter` until you have 2+ providers to justify the abstraction as its own package), `/infrastructure/terraform`, `/infrastructure/kubernetes`.

---

## 8. Security (MVP baseline, not deferred)

Unlike infra/billing, these are **not** safe to skip even at MVP scale:
- Prompt injection detection lives in the Prompt Safety Agent (day one — this is core to the product, not an add-on)
- Rate limiting on `/api/v1/generations` (cheap to add via FastAPI middleware, expensive to bolt on after abuse happens)
- Env-based secrets (`.env`, never committed) from day one
- JWT auth on all endpoints from day one — even single-tenant, this is the seam that becomes RBAC/tenant-isolation later

Deferred: OAuth (JWT + email/password is enough for MVP), full tenant isolation (single-tenant MVP), watermarking (also see §9.3 — this is a compliance requirement in some markets, not purely a security add-on), signed URLs (add once assets are public-facing).

**See §9 for legal/compliance considerations (CSAM reporting, children's privacy, content licensing, real-person likeness) that sit alongside this technical security baseline.**

---

## 9. Legal & Compliance Considerations

**This section is a map of where a lawyer's time needs to go, not a substitute for that review.** None of this is legal advice. Two items below (§9.1, §9.2) are marked as **pre-build blockers** — they change what the architecture is allowed to do, not just what paperwork surrounds it — and should get counsel's eyes before the kids-mode or moderation-logging code is written, even at MVP/portfolio stage.

### 9.1 Mandatory CSAM Reporting (NCMEC) — PRE-BUILD BLOCKER

If any component of this platform detects, generates, or receives an attempt to generate child sexual abuse material, US federal law (18 U.S.C. § 2258A) requires reporting to the NCMEC CyberTipline. This is a legal duty, not a moderation-policy choice, and carries penalties for non-compliance.

**Architectural implication:** the zero-tolerance BLOCK described in §4.1 handles *prevention* — it does not by itself satisfy the *reporting* obligation for anything that's attempted or that slips through. This needs a dedicated reporting pathway designed alongside the Moderation Agent, not bolted on later:
- A separate, access-restricted `csam_report_queue` table (not the general `pipeline_trace`) capturing what's legally required for a CyberTipline report, with strict retention and access controls
- A designated internal process (even at portfolio/single-developer scale, this should be documented) for what happens when the zero-tolerance filter fires on this specific category
- Counsel input on retention period and access restrictions for this table specifically — it holds materially different risk than ordinary moderation logs

### 9.2 Children's Privacy (COPPA + State Equivalents) — PRE-BUILD BLOCKER

Kids mode implies handling children's data. COPPA requires **verifiable parental consent** before collecting personal information from under-13 users, strict data minimization, and no behavioral targeting/advertising to children. State laws (e.g., California's Age-Appropriate Design Code) layer on further obligations: privacy-by-default settings, prohibition on manipulative design patterns, and documented Data Protection Impact Assessments for products likely to be accessed by children.

**Architectural implication:** the "parent dashboard" feature listed in the original full-vision spec is a **legal requirement**, not a UX nice-to-have — it's the likely mechanism for verifiable parental consent. This reframes its priority: it can still be a Phase 2 *feature build*, but the underlying consent/data-minimization requirements need to be decided before any real child user data (not synthetic test data) touches the `kids` audience path, even in MVP.

### 9.3 AI-Generated Content Disclosure / Labeling

The EU AI Act (Article 50) and a growing number of jurisdictions require AI-generated video/audio to carry machine-readable synthetic-content labeling. **Reclassification from the original spec:** "watermarking" was listed there as an abuse-prevention/security feature; it should also be tracked as a compliance requirement for specific markets, which may change its priority relative to purely technical security items.

### 9.4 Right of Publicity / Real-Person Deepfakes

Prompts requesting video of a named or clearly identifiable real person cross into a fast-moving patchwork of state right-of-publicity and deepfake statutes — several states now specifically regulate non-consensual likeness generation, with heightened penalties for sexual or political deepfakes.

**Architectural implication:** add "real, identifiable person" as its own moderation category, checked alongside the zero-tolerance list in §4.1 — practically, this means the Prompt Safety Agent and Moderation Agent need a named-person/likeness detector, not just the content-category classifiers already scoped.

### 9.5 Stock Footage Licensing

Pexels/Pixabay licenses generally permit commercial use without attribution, but both carry carve-outs: no implying endorsement by identifiable people in the footage, restrictions against illegal/pornographic/defamatory use, and revocability if a contributor pulls a clip. Acceptable as-is for a personal portfolio demo; needs a documented license review (which clips, which license version, any revocation monitoring) before any path to monetization.

### 9.6 Third-Party AI Provider Terms

Every AI vendor integrated (OpenAI, ElevenLabs, and any video-gen API added in Phase 2+) has its own usage policy — typically prohibiting sexual content, requiring the integrator to implement their own moderation, and restricting real-person deepfakes. The moderation design in §4 should be explicitly checked against each provider's actual current terms, not just general law, since a ToS violation can revoke API access independent of whether anything illegal occurred.

### 9.7 Copyright Ownership of AI-Generated Output

The US Copyright Office's current position is that purely AI-generated content without meaningful human authorship isn't copyrightable. **Architectural/product implication:** Terms of Service cannot unconditionally promise users "you own your generated video" — this needs a caveat, and it also affects whether the platform itself can assert rights against unauthorized copying of generated output.

### 9.8 DMCA Safe Harbor

If prompts could cause reproduction of copyrighted material (a stock clip misused, generated text reproducing protected content), DMCA safe-harbor protection is worth having — it requires a registered DMCA agent and a notice-and-takedown process documented in the ToS. Low cost to set up; meaningfully protective if skipped and a claim arises.

### 9.9 General Data Privacy (GDPR/CCPA)

Standard obligations for any web app collecting user data: a privacy policy, data subject access/deletion rights, and data processing agreements with every AI vendor called (OpenAI, ElevenLabs, etc.), since user prompts leave platform infrastructure to reach them.

### 9.10 Terms of Service / Acceptable Use Policy

Needs to explicitly cover: prohibited content categories (mirroring the moderation list in §4.1, including the real-person restriction in §9.4), indemnification, limitation of liability, the content-ownership caveat from §9.7, and account termination for abuse.

### 9.11 Sequencing Relative to the Build

§9.1 (NCMEC) and §9.2 (COPPA) are the two items that change the architecture itself — what gets stored, how kids-mode data flows, what the incident-response path looks like — rather than just requiring a policy document. These should be resolved with counsel before the kids-mode and moderation-logging code is written. The remaining items (§9.3–§9.10) are real but more conventional startup-legal-hygiene items that can reasonably track alongside Phase 1–2 feature work, provided they're resolved before any monetization or real (non-synthetic) user data is involved.



| Phase | Adds |
|---|---|
| **Phase 0 — MVP (this doc, days to ~2 weeks)** | 5-agent pipeline; stock-footage + programmatic assembly adapter ($0 cash); deterministic zero-tolerance moderation (sexual/violent/horror, all audiences) with keyword + LLM classifier + semantic similarity filter; adversarial safety test suite in CI; structured `reasons`, `quality_score`, idempotency keys, asset versioning; binary kids-mode flag; Docker Compose + MinIO + Postgres-in-Docker, all free-tier |
| **Phase 1 — quality upgrade, still $0 cash** | Optional local diffusion/Blender adapter for developers with a GPU; render quality gating + storyboard fallback fully tuned; embedding-based semantic filter expanded with a larger known-bad corpus |
| **Phase 2** | 2nd *paid* video provider (validates adapter abstraction, first real cash spend, done deliberately not accidentally); age-bucketed kids mode; human review queue for non-zero-tolerance FLAGGED content; OpenTelemetry tracing |
| **Phase 3** | Character Consistency Agent, frame/audio moderation, subtitle/audio services split out, Stripe billing |
| **Phase 4** | Multi-tenant, K8s, Terraform, admin/parent dashboards, full RBAC |

**Note on what moved:** the adversarial safety test suite moved from "Phase 5 testing" in v1 to Phase 0 — given the zero-tolerance non-negotiable, shipping the pipeline without it isn't a phased rollout, it's shipping unverified safety claims.

---

## 11. What to Say About This in an Interview

This doc itself is a talking point: it shows you can take an unbounded spec, apply judgment about what's load-bearing vs. deferrable, and design seams so the deferred parts don't require rewrites. That's the actual job of an AI architect — not "can you list every safety category," but "can you sequence a build so each phase is real and none of it gets thrown away."
