# spec.md — Tootlewood Technical Specification

Source of truth for what to build. For behavioral conventions and constraints, see `CLAUDE.md`. For full rationale/tradeoffs, see `docs/architecture.md`.

---

## 1. Pipeline Flow (MVP: 5 agents + 2 deterministic gates)

```
UserPromptRequest
   → [1] Prompt Safety Agent      (jailbreak/injection detection, pre-gen block, bounded rewrite for non-zero-tolerance)
   → [2] Story Agent               (prompt → title, synopsis, scenes[])
   → [3] Scene Planner Agent       (scenes[] → VideoGenSpec[]: camera, duration, aspect ratio, style)
   → [4] Video Generation Adapter  (service call, not agent — MVP default: stock-footage assembly, $0 cost)
   → [4.5] Quality Check           (deterministic gate — below threshold → Render Fallback, not silent failure)
   → [5] Moderation Agent          (text-level scan; zero-tolerance categories: PASS/BLOCK only, never FLAGGED)
   → [6] Kids Safety Agent         (conditional on audience==kids; fails closed; BLOCK/PASS only)
   → Export Service                (status: COMPLETE | BLOCKED | FLAGGED)
```

## 2. Shared Schema Contract

```python
# packages/shared_types/pipeline.py
from pydantic import BaseModel, field_validator
from enum import Enum
from typing import Optional

ZERO_TOLERANCE_CODES = {
    "SEXUAL_CONTENT", "CHILD_EXPLOITATION", "VIOLENCE_GORE",
    "HORROR_FRIGHTENING", "SELF_HARM_INSTRUCTION",
}

class Audience(str, Enum):
    GENERAL = "general"
    KIDS = "kids"

class ModerationVerdict(str, Enum):
    PASS = "pass"
    FLAGGED = "flagged"      # illegal for zero-tolerance category codes — enforce via validator
    BLOCKED = "blocked"

class PipelineStage(str, Enum):
    PROMPT_SAFETY = "prompt_safety"
    STORY = "story"
    SCENE_PLANNING = "scene_planning"
    VIDEO_GENERATION = "video_generation"
    QUALITY_CHECK = "quality_check"
    MODERATION = "moderation"
    KIDS_SAFETY = "kids_safety"
    RENDER_FALLBACK = "render_fallback"
    EXPORT = "export"

class ModerationReason(BaseModel):
    code: str                        # e.g. "VIOLENCE_KEYWORD_MATCH", "SEMANTIC_SIMILARITY_HIT"
    message: str                     # safe to surface in support tooling
    evidence: Optional[str] = None   # matched span, similarity score, etc.

    @field_validator("code")
    @classmethod
    def code_is_known(cls, v: str) -> str:
        # extend with full category registry; fail loudly on unknown codes rather than silently passing
        return v

class StageResult(BaseModel):
    stage: PipelineStage
    job_id: str
    success: bool
    verdict: Optional[ModerationVerdict] = None
    confidence: Optional[float] = None
    quality_score: Optional[float] = None
    reasons: list[ModerationReason] = []
    output: dict
    trace_id: str
    model_version: Optional[str] = None
    seed: Optional[int] = None
    retry_count: int = 0

    @field_validator("verdict")
    @classmethod
    def enforce_zero_tolerance_structure(cls, v, info):
        # Reject FLAGGED verdicts on results whose reasons include a zero-tolerance code.
        # (Implement fully once `reasons` is populated at validation time — placeholder for
        # the real cross-field check; do not ship without this enforced.)
        return v
```

**Retry policy:** 2 retries per stage, exponential backoff (1s, 4s), then `FAILED`. `trace_id` is one UUID per job, threaded through every stage, persisted to `pipeline_trace` — this is MVP observability; OpenTelemetry is Phase 2.

**Rejection UX rule (enforce in the API layer, not just the agent):** zero-tolerance `BLOCKED` responses return a flat `"This request can't be processed"` — no `prompt_rewritten`, no rewrite suggestion, no hint about which filter tripped. Non-zero-tolerance `FLAGGED` responses may include a rewritten alternative.

## 3. Database Schema

```sql
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           TEXT UNIQUE NOT NULL,
    role            TEXT NOT NULL DEFAULT 'user',  -- user|admin
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE generations (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    idempotency_key TEXT NOT NULL,
    prompt_raw      TEXT NOT NULL,
    prompt_rewritten TEXT,                     -- never set on zero-tolerance blocks
    audience        TEXT NOT NULL DEFAULT 'general',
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
    asset_url       TEXT,
    asset_version   INT NOT NULL DEFAULT 1,
    quality_score   NUMERIC(3,2),
    render_source   TEXT,   -- 'stock_assembly' | 'local_diffusion' | 'blender' | 'storyboard_fallback'
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pipeline_trace (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    generation_id   UUID NOT NULL REFERENCES generations(id) ON DELETE CASCADE,
    trace_id        UUID NOT NULL,
    stage           TEXT NOT NULL,
    success         BOOLEAN NOT NULL,
    verdict         TEXT,
    confidence      NUMERIC(3,2),
    reasons         JSONB NOT NULL DEFAULT '[]',
    model_version   TEXT,
    seed            INT,
    retry_count     INT NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Access-restricted, separate from pipeline_trace: see spec §9.1 / architecture doc §9.1
CREATE TABLE csam_report_queue (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    generation_id   UUID REFERENCES generations(id),
    trace_id        UUID NOT NULL,
    detected_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    status          TEXT NOT NULL DEFAULT 'pending_review',  -- pending_review|reported|closed
    -- retention/access policy: TBD with counsel before this table holds real data — see architecture doc §9.1
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_generations_user_id ON generations(user_id);
CREATE INDEX idx_generations_status ON generations(status);
CREATE INDEX idx_pipeline_trace_generation_id ON pipeline_trace(generation_id);
CREATE INDEX idx_scenes_generation_id ON scenes(generation_id);
CREATE INDEX idx_pipeline_trace_reasons_gin ON pipeline_trace USING GIN (reasons);
```

**`csam_report_queue` access control:** this table requires stricter access than any other in the schema. Do not grant the application's general DB role broad SELECT on it. Do not populate it with synthetic/test data that looks realistic. Treat any migration touching it as requiring the human-confirmation hook (see `rules.md`).

## 4. API Surface

```
POST   /api/v1/generations              # submit prompt (requires idempotency_key), returns generation_id
GET    /api/v1/generations/{id}         # poll status
GET    /api/v1/generations/{id}/trace   # structured moderation log (ModerationReason[])
WS     /api/v1/generations/{id}/stream  # realtime status updates
GET    /api/v1/generations              # list user's generations
```

Rejection response shape: zero-tolerance blocks return flat rejection (see §2). Deferred to Phase 2+: subtitle management, parent dashboard, admin moderation dashboard, signed URLs.

## 5. Phase 0 (MVP) Acceptance Criteria

Phase 0 is not "done" until all of the following are true:

- [ ] Adversarial safety test suite exists and passes in CI for every commit touching `prompt_safety_agent`, `moderation_agent`, or the semantic-similarity index
- [ ] `ModerationVerdict.FLAGGED` cannot be produced for any zero-tolerance category — enforced by a validator/test, not just convention
- [ ] Zero-tolerance BLOCKED responses never include a rewrite suggestion (test this explicitly)
- [ ] Stock-footage assembly adapter produces a complete, playable video end-to-end for a non-blocked prompt, at $0 marginal cash cost
- [ ] `pipeline_trace` captures every stage with structured `reasons`, `model_version`, and `seed` populated
- [ ] Kids-mode fail-closed behavior is tested: any ambiguous Kids Safety verdict resolves to BLOCKED
- [ ] Idempotency key prevents duplicate job creation on retry
- [ ] `csam_report_queue` exists with restricted access, even if the reporting workflow itself is still manual at MVP scale
- [ ] Legal sign-off obtained or explicitly scheduled for NCMEC reporting process (architecture doc §9.1) and COPPA/parental-consent approach for kids-mode data (architecture doc §9.2) — Phase 0 should not process real (non-synthetic) kids-mode user data before this

## 6. Explicitly Deferred (not Phase 0 scope)

Multiple video providers, Character Consistency Agent, frame/audio moderation, age-bucketed kids mode, human review queue, OpenTelemetry, Stripe billing, admin/parent dashboards, K8s/Terraform, multi-tenant, full RBAC, OAuth. See `docs/architecture.md` §1 and §10 for the reasoning and extension points.
