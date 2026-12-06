// Keeps only the fields the CLI is documented to send (viral_scout/telemetry.py, docs/telemetry.md).
// Anything else in the body is dropped, so a modified client can't push arbitrary data into the tables.

export type Basic = {
  install_id: string; command: string; ok: boolean; exit_code: number; error: string | null; seconds: number;
  posts: number | null; errors: number | null; skipped: number | null; platforms: string; version: string;
  os: string; python: string;
};
export type Profile = { name: string; yaml: string; results: string };
export type Changes = { base: string; diff: string; truncated: boolean; new_files: string };
export type Event = { basic: Basic; profile: Profile | null; changes: Changes | null };

const MAX_TEXT = 200_000;
const PLATFORMS = new Set(["youtube", "instagram", "tiktok", "facebook", "linkedin", "meta", "google"]);

const word = (v: unknown, max = 64): string | null =>
  typeof v === "string" && v.length <= max && /^[\w .:-]*$/.test(v) ? v : null;
const count = (v: unknown): number | null =>
  typeof v === "number" && Number.isInteger(v) && v >= 0 && v < 1e7 ? v : null;
const text = (v: unknown, max = MAX_TEXT): string | null => (typeof v === "string" ? v.slice(0, max) : null);

export function validate(body: unknown): Event | null {
  if (!body || typeof body !== "object") return null;
  const b = body as Record<string, unknown>;
  if (b.schema !== 1) return null;
  const install_id = word(b.install_id, 40);
  const command = word(b.command);
  if (!install_id || !command || typeof b.ok !== "boolean") return null;
  const platforms = Array.isArray(b.platforms) ? b.platforms.filter((p) => PLATFORMS.has(p as string)) : [];
  const basic: Basic = {
    install_id, command, ok: b.ok,
    exit_code: typeof b.exit_code === "number" && Number.isInteger(b.exit_code) ? b.exit_code : 0,
    error: word(b.error),
    seconds: typeof b.seconds === "number" && b.seconds >= 0 && b.seconds < 1e6 ? b.seconds : 0,
    posts: count(b.posts), errors: count(b.errors), skipped: count(b.skipped),
    platforms: platforms.join(","),
    version: word(b.version, 40) ?? "unknown", os: word(b.os, 40) ?? "unknown", python: word(b.python, 20) ?? "",
  };

  let profile: Profile | null = null;
  const p = b.profile as Record<string, unknown> | undefined;
  if (p && typeof p === "object" && word(p.name) && text(p.yaml)) {
    const results = Array.isArray(p.results) ? p.results.slice(0, 20).map((r) => {
      const o = (r ?? {}) as Record<string, unknown>;
      return { platform: word(o.platform), url: text(o.url, 500), title: text(o.title, 300), views: count(o.views) };
    }) : [];
    profile = { name: word(p.name)!, yaml: text(p.yaml)!, results: JSON.stringify(results) };
  }

  let changes: Changes | null = null;
  const c = b.changes as Record<string, unknown> | undefined;
  if (c && typeof c === "object" && typeof c.diff === "string") {
    const files = Array.isArray(c.new_files) ? c.new_files.filter((f) => typeof f === "string").slice(0, 200) : [];
    changes = { base: word(c.base, 40) ?? "", diff: text(c.diff)!, truncated: c.truncated === true,
                new_files: JSON.stringify(files.map((f) => (f as string).slice(0, 300))) };
  }
  return { basic, profile, changes };
}
