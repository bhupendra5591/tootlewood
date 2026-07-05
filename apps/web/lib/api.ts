// Client for the FastAPI gateway's documented surface (spec.md §4). There is
// no login endpoint in that surface yet, so callers pass a bearer token they
// obtained out-of-band — see the dev-token note in app/page.tsx.

export type GenerationStatus = "queued" | "processing" | "complete" | "blocked" | "flagged" | "failed";

export interface Generation {
  id: string;
  status: GenerationStatus;
  created_at: string;
  message?: string | null;
  prompt_rewritten?: string | null;
}

export interface CreateGenerationInput {
  prompt: string;
  idempotency_key: string;
}

export interface Scene {
  scene_order: number;
  description: string;
  duration_seconds: number;
  dialogue?: string | null;
  asset_url?: string | null;
  quality_score?: number | null;
  render_source?: string | null;
}

async function request<T>(baseUrl: string, path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...init?.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed with status ${response.status}`);
  }

  return response.json();
}

export function createGeneration(baseUrl: string, token: string, input: CreateGenerationInput): Promise<Generation> {
  return request<Generation>(baseUrl, "/api/v1/generations", token, {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function getGeneration(baseUrl: string, token: string, id: string): Promise<Generation> {
  return request<Generation>(baseUrl, `/api/v1/generations/${id}`, token);
}

export function getGenerationScenes(baseUrl: string, token: string, id: string): Promise<Scene[]> {
  return request<Scene[]>(baseUrl, `/api/v1/generations/${id}/scenes`, token);
}

export const TERMINAL_STATUSES: GenerationStatus[] = ["complete", "blocked", "flagged", "failed"];
