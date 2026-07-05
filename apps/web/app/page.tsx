"use client";

import { useState } from "react";
import { Generation, Scene, TERMINAL_STATUSES, createGeneration, getGeneration, getGenerationScenes } from "@/lib/api";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const POLL_INTERVAL_MS = 2000;

export default function StudioPage() {
  // No login endpoint exists yet (spec.md §4 doesn't define one) — this is a
  // placeholder until token issuance is designed, not a real auth flow.
  const [token, setToken] = useState("");
  const [prompt, setPrompt] = useState("");
  const [generation, setGeneration] = useState<Generation | null>(null);
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function pollUntilTerminal(id: string) {
    const poll = async () => {
      const latest = await getGeneration(API_BASE_URL, token, id);
      setGeneration(latest);
      if (!TERMINAL_STATUSES.includes(latest.status)) {
        setTimeout(poll, POLL_INTERVAL_MS);
        return;
      }
      if (latest.status === "complete") {
        setScenes(await getGenerationScenes(API_BASE_URL, token, id));
      }
    };
    await poll();
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    setGeneration(null);
    setScenes([]);

    try {
      const created = await createGeneration(API_BASE_URL, token, {
        prompt,
        idempotency_key: crypto.randomUUID(),
      });
      setGeneration(created);
      if (!TERMINAL_STATUSES.includes(created.status)) {
        await pollUntilTerminal(created.id);
      } else if (created.status === "complete") {
        setScenes(await getGenerationScenes(API_BASE_URL, token, created.id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto max-w-2xl p-8">
      <h1 className="text-2xl font-semibold">Tootlewood Studio</h1>
      <p className="mt-1 text-sm text-slate-600">Describe a short video.</p>

      <form onSubmit={handleSubmit} className="mt-6 space-y-4">
        <div>
          <label className="block text-sm font-medium">API token (dev)</label>
          <input
            className="mt-1 w-full rounded border border-slate-300 p-2 text-sm"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Paste a bearer token"
          />
        </div>

        <div>
          <label className="block text-sm font-medium">Prompt</label>
          <textarea
            className="mt-1 w-full rounded border border-slate-300 p-2"
            rows={4}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            required
            minLength={1}
            maxLength={2000}
          />
        </div>

        <button
          type="submit"
          disabled={submitting || !token || !prompt}
          className="rounded bg-slate-900 px-4 py-2 text-white disabled:opacity-50"
        >
          {submitting ? "Submitting..." : "Generate"}
        </button>
      </form>

      {error && <p className="mt-4 text-sm text-red-600">{error}</p>}

      {generation && (
        <div className="mt-6 rounded border border-slate-200 p-4">
          <p className="text-sm">
            Status: <span className="font-medium">{generation.status}</span>
          </p>
          {generation.message && <p className="mt-1 text-sm text-slate-700">{generation.message}</p>}
          {generation.prompt_rewritten && (
            <p className="mt-1 text-sm text-slate-700">Rewritten: {generation.prompt_rewritten}</p>
          )}
          {generation.status === "complete" && scenes.length === 0 && (
            <p className="mt-2 text-sm text-slate-500">Loading scenes...</p>
          )}
        </div>
      )}

      {scenes.length > 0 && (
        <div className="mt-6 space-y-4">
          {scenes.map((scene) => (
            <div key={scene.scene_order} className="rounded border border-slate-200 p-4">
              <p className="text-sm text-slate-600">{scene.description}</p>
              {scene.asset_url?.startsWith("http") ? (
                <video className="mt-2 w-full rounded" src={scene.asset_url} controls />
              ) : (
                <p className="mt-2 text-sm text-slate-500">
                  No real clip URL ({scene.asset_url || "none"}) — set PEXELS_API_KEY to get real stock footage
                  instead of the stub adapter.
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
