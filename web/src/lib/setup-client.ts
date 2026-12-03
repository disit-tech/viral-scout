/** The setup checklist from `python -m viral_scout setup-check` (api/setup-check), loaded once per page and shared
 *  by SetupNeeds and the Run buttons (which disable themselves while their feature misses something required). */
export type Fix =
  | { kind: "key"; name: string; use: string }
  | { kind: "field"; path: string }
  | { kind: "page"; href: string }
  | { kind: "doc"; href: string }
  | { kind: "command"; text: string };
export type SetupItem = { id: string; label: string; done: boolean; optional: boolean; detail: string; fix: Fix | null };
export type SetupSection = { id: string; title: string; href: string; optional?: boolean; open: number; total: number; items: SetupItem[] };
export type SetupData = { global: SetupItem[]; profiles: Record<string, { display: string; error?: string; sections: SetupSection[] }> };

let cache: Record<string, Promise<SetupData | null>> = {};
export function loadSetup(profile = ""): Promise<SetupData | null> {
  cache[profile] ??= fetch(`/api/setup-check${profile ? `?profile=${encodeURIComponent(profile)}` : ""}`)
    .then((r) => (r.ok ? r.json() : null)).then((d) => (d && !d.error ? d : null)).catch(() => null);
  return cache[profile];
}
export const resetSetup = () => { cache = {}; };

/** Which checklist section a dashboard job belongs to. */
const JOB_SECTION: Record<string, string> = { videos: "videos", "videos-full": "videos", ads: "ads", "ads-rescore": "ads", demand: "demand", perf: "performance" };

/** The required items a job still misses (empty = ready). The "first run" item never blocks, since the button is that
 *  run, except for a re-score, which needs an earlier run. */
export function blockers(data: SetupData | null, profile: string, job: string): SetupItem[] {
  const sec = data?.profiles[profile]?.sections.find((s) => s.id === JOB_SECTION[job]);
  if (!sec) return [];
  return sec.items.filter((i) => !i.done && !i.optional && (i.id !== "run" || job === "ads-rescore"));
}
