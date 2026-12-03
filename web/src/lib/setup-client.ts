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

/** The items a button needs that are missing. ids: a program from the global list ("claude", "ffmpeg", "whisper") or
 *  "<section>.<item>" of the business (e.g. "business.vault"). Optional items never block. */
export function missingFor(data: SetupData | null, profile: string, ids: string[]): SetupItem[] {
  if (!data) return [];
  const secs = data.profiles[profile]?.sections ?? [];
  return ids.flatMap((id) => {
    const [sec, item] = id.includes(".") ? id.split(".") : [null, id];
    const it = sec ? secs.find((s) => s.id === sec)?.items.find((i) => i.id === item) : data.global.find((i) => i.id === item);
    return it && !it.done && !it.optional ? [it] : [];
  });
}

/** Where a missing setup item is fixed: the settings field, the key on Setup, or a page. Install commands have no
 *  page: they show as text with the command in the tooltip. */
export function fixHref(fix: Fix | null, profile: string): string | null {
  if (!fix) return null;
  if (fix.kind === "field") return `/p/${encodeURIComponent(profile)}/settings#f-${fix.path}`;
  if (fix.kind === "key") return `/setup?use=${fix.use}#key-${fix.name}`;
  if (fix.kind === "page" || fix.kind === "doc") return fix.href;
  return null;
}
