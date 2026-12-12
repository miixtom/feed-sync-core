// Independent, optional scheduler. No private repository access or notifications.
const API = "https://api.github.com/repos/miixtom/feed-sync-core/actions/workflows/connection-check.yml";
const OBSERVATION = new Set(["Observation scan (schedule)", "Observation scan (dispatch)"]);
const ACTIVE = new Set(["queued", "in_progress", "requested", "waiting", "pending"]);
const WINDOW = 270_000;
const ACTIVE_LIMIT = 900_000;

export function decide(runs, now) {
  if (!Array.isArray(runs) || !Number.isFinite(now)) throw new Error("invalid evidence");
  for (const r of runs) {
    if (!r || typeof r.status !== "string" || !Number.isFinite(Date.parse(r.created_at))) {
      throw new Error("invalid run metadata");
    }
    const age = now - Date.parse(r.created_at);
    if (age < -30_000) throw new Error("unexpected future run");
    // All active runs share the collector's concurrency group.
    if (ACTIVE.has(r.status)) {
      if (age > ACTIVE_LIMIT) throw new Error("stale active workflow; inspect GitHub");
      return "active";
    }
  }
  for (const r of runs) {
    if (OBSERVATION.has(r.display_title) && ["schedule", "workflow_dispatch"].includes(r.event)
        && r.status === "completed" && r.conclusion === "success"
        && now - Date.parse(r.created_at) < WINDOW) return "recent";
  }
  return "dispatch";
}

export async function tick(env, fetcher = fetch, now = Date.now()) {
  if (typeof env.GITHUB_ACTIONS_TOKEN !== "string" || !env.GITHUB_ACTIONS_TOKEN) {
    throw new Error("scheduler secret missing");
  }
  const headers = {
    "Authorization": "Bearer " + env.GITHUB_ACTIONS_TOKEN,
    "Accept": "application/vnd.github+json",
    "User-Agent": "feed-sync-scheduler",
    "X-GitHub-Api-Version": "2022-11-28",
    "Content-Type": "application/json",
  };
  // Workers support manual without compatibility flags. Both ok checks reject 3xx.
  const response = await fetcher(API + "/runs?branch=main&per_page=30", {
    headers, redirect: "manual",
  });
  if (!response.ok) throw new Error("GitHub read failed: " + response.status);
  const data = await response.json();
  const decision = decide(data.workflow_runs, now);
  if (decision !== "dispatch") return decision;
  const result = await fetcher(API + "/dispatches", {
    method: "POST", headers, redirect: "manual",
    body: JSON.stringify({ref:"main",inputs:{mode:"observe"}}),
  });
  if (!result.ok) throw new Error("GitHub dispatch failed: " + result.status);
  return "dispatched";
}

export default {
  async scheduled(controller, env) {
    // No token, response body or offer details in logs.
    console.log("scheduler:", await tick(env));
  },
  async fetch() { return new Response("Not found", {status:404}); },
};
