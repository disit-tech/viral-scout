"use client";

import { useState } from "react";

// Settings → Brand look. The business's colors and fonts, read from its website (viral_scout/video/brand.py), used by
// every video, caption, still, 3D film overlay and ad image. A color set here overrides the site's (video.colors.*).

export type Brand = {
  ok?: boolean;
  error?: string | null;
  source: { kind: "repo" | "url"; where: string } | null;
  at?: number | null;
  site: Record<string, string>;
  roles: Record<string, string>;
  site_colors: Record<string, string>;
  overrides: Record<string, string>;
  colors: Record<string, string>;
  fonts: { role: string; family: string; base: string; weight: number; file: string }[];
  font_errors: string[];
};

const ROLES: [string, string, string][] = [
  ["bg", "Background", "Cards, end cards, label plates"],
  ["accent", "Accent", "The spoken word in captions, headline highlights, lines, the brand label"],
  ["accent_2", "Second accent", "Highlights next to the accent"],
  ["text", "Text", "Text on cards"],
  ["muted", "Secondary text", "Source lines, small print"],
  ["bg_deep", "Deep background", "Behind text over footage"],
  ["bg_light", "Light background", "Panels on cards"],
  ["caption", "Caption words", "Captions on every video"],
  ["caption_outline", "Caption outline", "The stroke around captions"],
];
const FONT_ROLE: Record<string, string> = { display: "Headlines + captions", body_bold: "Labels", body: "Small text" };

const inputCls = "w-full rounded-lg border border-line bg-panel-2 px-3 py-1.5 text-sm outline-none focus:border-accent";
const isHex = (s: string) => /^#[0-9a-f]{6}$/i.test(s);

function ago(at?: number | null) {
  if (!at) return "";
  const m = Math.round((Date.now() / 1000 - at) / 60);
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 48 * 60 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
}

export default function BrandLook({ name, initial, fields }: { name: string; initial: Brand | null; fields: Record<string, unknown> }) {
  const [brand, setBrand] = useState<Brand | null>(initial);
  const savedUrl = String(fields["studio.site_url"] ?? ""), savedRepo = String(fields["studio.site_repo"] ?? "");
  const [url, setUrl] = useState(savedUrl);
  const [repo, setRepo] = useState(savedRepo);
  const [saved, setSaved] = useState({ url: savedUrl, repo: savedRepo, own: initial?.overrides ?? {} });
  const [own, setOwn] = useState<Record<string, string>>(initial?.overrides ?? {});
  const [active, setActive] = useState("accent");
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  const site = brand?.site ?? {};
  const used = (k: string) => own[k] || site[k] || brand?.colors[k] || "";
  const changed = [
    url !== saved.url && "studio.site_url",
    repo !== saved.repo && "studio.site_repo",
    ...ROLES.map(([k]) => (own[k] ?? "") !== (saved.own[k] ?? "") && `video.colors.${k}`),
  ].filter(Boolean) as string[];
  const bad = ROLES.find(([k]) => own[k] && !isHex(own[k]));
  const palette = Object.entries(brand?.site_colors ?? {}).filter(([, h], i, a) => a.findIndex(([, x]) => x === h) === i);

  async function reload(refresh: boolean) {
    const r = refresh
      ? await fetch("/api/brand", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ profile: name }) })
      : await fetch(`/api/brand?profile=${encodeURIComponent(name)}`);
    const b = await r.json().catch(() => ({ ok: false, error: "request failed" }));
    if (b.ok) setBrand(b);
    return b as Brand & { ok: boolean };
  }

  async function save() {
    setBusy("save"); setNote(null);
    const cur = await fetch(`/api/profile?profile=${encodeURIComponent(name)}`).then((x) => x.json()).catch(() => null);
    if (!cur?.ok) { setBusy(null); setNote({ ok: false, text: cur?.error ?? "Couldn't read the profile" }); return; }
    const set: Record<string, string> = {};
    for (const p of changed) {
      if (p === "studio.site_url") set[p] = url.trim();
      else if (p === "studio.site_repo") set[p] = repo.trim();
      else set[p] = (own[p.slice("video.colors.".length)] ?? "").toLowerCase();
    }
    const r = await fetch("/api/profile", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ profile: name, base: cur.base, set }) })
      .then((x) => x.json()).catch(() => ({ ok: false, error: "request failed" }));
    if (!r.ok) { setBusy(null); setNote({ ok: false, text: r.error ?? "Not saved" }); return; }
    setSaved({ url, repo, own: { ...own } });
    const sourceChanged = changed.some((p) => p.startsWith("studio."));
    const b = await reload(sourceChanged);
    setBusy(null);
    setNote(b.ok && !b.error
      ? { ok: true, text: sourceChanged ? "Saved, and the site was read again. Every new video and ad uses this look." : "Saved. Every new video and ad uses this look." }
      : { ok: false, text: `Saved, but the site couldn't be read: ${b.error}` });
  }

  async function refresh() {
    setBusy("refresh"); setNote(null);
    const b = await reload(true);
    setBusy(null);
    setNote(b.ok && !b.error ? { ok: true, text: "Read the site again." } : { ok: false, text: b.error ?? "Couldn't read the site" });
  }

  const display = brand?.fonts.find((f) => f.role === "display");
  const body = brand?.fonts.find((f) => f.role === "body") ?? brand?.fonts.find((f) => f.role === "body_bold");
  const fam = (f?: { file: string }) => (f ? `brand-${f.file.replace(/\W/g, "")}` : "");
  const faces = (brand?.fonts ?? []).map((f) => `@font-face{font-family:"${fam(f)}";src:url("/api/brand?profile=${encodeURIComponent(name)}&font=${f.file}") format("truetype");}`).join("\n");

  return (
    <section id="brand" className="scroll-mt-20 rounded-2xl border border-line bg-panel">
      <style>{faces}</style>
      <header className="border-b border-line px-4 py-3">
        <h2 className="font-semibold">Brand look</h2>
        <p className="mt-0.5 max-w-3xl text-xs text-muted">
          The colors and fonts every video, caption, still, 3D film and ad image uses. They are read from the business&apos;s website.
          A color you set here replaces the site&apos;s for that role.
        </p>
      </header>

      <div className="space-y-5 p-4">
        {/* where the look comes from */}
        <div className="grid gap-1.5 md:grid-cols-[220px_1fr] md:gap-4">
          <div>
            <label className="text-sm font-medium">Website{url !== saved.url && <span className="ml-1 text-viral">•</span>}</label>
            <p className="mt-0.5 text-xs text-muted">The colors and fonts are read from this site&apos;s home page.</p>
          </div>
          <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com" className={inputCls} />
        </div>
        <div className="grid gap-1.5 md:grid-cols-[220px_1fr] md:gap-4">
          <div>
            <label className="text-sm font-medium">Website code folder{repo !== saved.repo && <span className="ml-1 text-viral">•</span>}</label>
            <p className="mt-0.5 text-xs text-muted">Optional. If the site&apos;s code is on this PC, it is read instead of the live site (exact tokens and fonts).</p>
          </div>
          <input value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="D:/repo/my-site" className={`${inputCls} font-mono text-xs`} />
        </div>

        <div className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-panel-2 px-3 py-2 text-xs">
          {brand?.source
            ? <span className="text-muted">Read from <code className="text-text">{brand.source.where}</code>{brand.at ? ` · ${ago(brand.at)}` : ""}</span>
            : <span className="text-mega">No website yet: videos use plain neutral colors. Add the website above.</span>}
          {brand?.error && <span className="text-mega">Couldn&apos;t read it: {brand.error}</span>}
          {brand?.source && (
            <button onClick={refresh} disabled={busy !== null} className="ml-auto rounded-lg border border-line px-2.5 py-1 text-muted hover:text-text disabled:opacity-40">
              {busy === "refresh" ? "Reading…" : "Read the site again"}
            </button>
          )}
        </div>

        {/* preview: a card and a caption in the real colors and fonts */}
        <div className="grid gap-4 md:grid-cols-[220px_1fr]">
          <div className="relative mx-auto aspect-[9/16] w-[180px] overflow-hidden rounded-xl border border-line" style={{ background: used("bg") }}>
            <div className="absolute left-3 top-3 text-[8px] font-bold tracking-[0.2em]" style={{ color: used("accent"), fontFamily: body ? fam(body) : undefined }}>BRAND LABEL</div>
            <div className="absolute inset-x-3 top-12 rounded-md p-2" style={{ background: used("bg_light") }}>
              <div className="text-[19px] leading-tight" style={{ color: used("text"), fontFamily: display ? fam(display) : undefined }}>
                Counters come <span style={{ color: used("accent") }}>last.</span>
              </div>
              <div className="mt-1 text-[9px]" style={{ color: used("muted"), fontFamily: body ? fam(body) : undefined }}>Source: an example line</div>
            </div>
            <div className="absolute inset-x-0 bottom-14 text-center text-[17px]"
              style={{ color: used("caption"), fontFamily: display ? fam(display) : undefined, WebkitTextStroke: `3px ${used("caption_outline")}`, paintOrder: "stroke fill" }}>
              every <span style={{ color: used("accent") }}>kitchen</span>
            </div>
            <div className="absolute inset-x-3 bottom-3 rounded-full py-1 text-center text-[9px] font-bold" style={{ background: used("accent"), color: used("bg_deep"), fontFamily: body ? fam(body) : undefined }}>Text us a photo</div>
          </div>

          <div className="min-w-0 space-y-4">
            {/* fonts */}
            <div>
              <h3 className="mb-1.5 text-sm font-medium">Fonts</h3>
              {brand?.fonts.length ? (
                <ul className="space-y-1.5">
                  {brand.fonts.map((f) => (
                    <li key={f.file} className="flex flex-wrap items-baseline gap-x-3 rounded-lg border border-line px-3 py-1.5">
                      <span className="text-xl" style={{ fontFamily: fam(f) }}>The quick brown fox, 1985 → 2026</span>
                      <span className="text-xs text-muted">{f.family} · {FONT_ROLE[f.role] ?? f.role}</span>
                    </li>
                  ))}
                </ul>
              ) : <p className="text-xs text-muted">No site fonts yet: Segoe UI is used.</p>}
              {brand?.font_errors.map((e) => <p key={e} className="mt-1 text-xs text-mega">{e}</p>)}
            </div>

            {/* the site's own palette: click one to use it for the selected role */}
            {palette.length > 0 && (
              <div>
                <h3 className="text-sm font-medium">Colors on the site</h3>
                <p className="mb-1.5 text-xs text-muted">Click a color to use it for <b className="text-text">{ROLES.find(([k]) => k === active)?.[1]}</b>.</p>
                <div className="flex flex-wrap gap-1.5">
                  {palette.map(([n, h]) => (
                    <button key={n} onClick={() => setOwn((o) => ({ ...o, [active]: h === site[active] ? "" : h }))} title={`${n} ${h}`}
                      className="flex items-center gap-1.5 rounded-full border border-line py-0.5 pl-0.5 pr-2 text-[11px] text-muted hover:text-text">
                      <span className="h-4 w-4 rounded-full border border-line" style={{ background: h }} />{n}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* the roles */}
        <div className="divide-y divide-line rounded-xl border border-line">
          {ROLES.map(([k, label, help]) => {
            const mine = own[k] ?? "";
            const value = used(k);
            const dirty = (own[k] ?? "") !== (saved.own[k] ?? "");
            return (
              <div key={k} onClick={() => setActive(k)}
                className={`grid cursor-pointer items-center gap-2 px-3 py-2 md:grid-cols-[220px_1fr_auto] ${active === k ? "bg-panel-2" : ""}`}>
                <div>
                  <span className="text-sm font-medium">{label}</span>{dirty && <span className="ml-1 text-viral">•</span>}
                  <p className="text-xs text-muted">{help}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input type="color" value={isHex(value) ? value : "#000000"} onChange={(e) => setOwn((o) => ({ ...o, [k]: e.target.value }))}
                    className="h-8 w-10 cursor-pointer rounded border border-line bg-transparent" aria-label={`${label} color`} />
                  <input value={mine || value} onChange={(e) => setOwn((o) => ({ ...o, [k]: e.target.value.trim() }))}
                    className={`w-28 rounded-lg border border-line bg-panel-2 px-2 py-1.5 font-mono text-xs outline-none focus:border-accent ${mine && !isHex(mine) ? "border-mega" : ""}`} />
                  <span className={`rounded px-1.5 py-0.5 text-[10px] ${mine ? "bg-viral/15 text-viral" : "bg-panel-2 text-muted"}`}>
                    {mine ? "your color" : site[k] ? `from the site${brand?.roles[k] ? `: ${brand.roles[k]}` : ""}` : "default"}
                  </span>
                </div>
                {mine ? (
                  <button onClick={(e) => { e.stopPropagation(); setOwn((o) => ({ ...o, [k]: "" })); }} className="text-xs text-muted hover:text-text">
                    Use the site&apos;s{site[k] ? ` (${site[k]})` : ""}
                  </button>
                ) : <span />}
              </div>
            );
          })}
        </div>
      </div>

      <footer className="sticky bottom-0 flex flex-wrap items-center gap-3 rounded-b-2xl border-t border-line bg-panel/95 px-4 py-2.5 backdrop-blur">
        <button onClick={save} disabled={!changed.length || busy !== null || Boolean(bad)}
          className="rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-ink disabled:cursor-default disabled:opacity-40">
          {busy === "save" ? "Saving…" : changed.length ? `Save ${changed.length} change${changed.length > 1 ? "s" : ""}` : "Saved"}
        </button>
        {changed.length > 0 && (
          <button onClick={() => { setUrl(saved.url); setRepo(saved.repo); setOwn({ ...saved.own }); }} className="text-xs text-muted hover:text-text">Undo</button>
        )}
        {bad && <span className="text-xs text-mega">{bad[1]}: a color like #1c2b3a</span>}
        {note && <span className={`text-xs ${note.ok ? "text-above" : "text-mega"}`}>{note.text}</span>}
      </footer>
    </section>
  );
}
