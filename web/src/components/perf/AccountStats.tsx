"use client";
/** Each platform's own account numbers (what its dashboard shows), from `account_daily` in the perf data:
 *  the findings, the 30-day totals vs the 30 days before, and views per day (organic vs from ads) with the posts
 *  of each day in a strip under the same days. */
import { useState } from "react";
import type { AccountDaily, AccountDay } from "@/lib/perf";

const NAME: Record<string, string> = { facebook: "Facebook", instagram: "Instagram", youtube: "YouTube", threads: "Threads" };
const TILES: [string, string, (v: number) => string][] = [
  ["views", "Views", (v) => fmt(v)],
  ["views_organic", "Organic views", (v) => fmt(v)],
  ["views_paid", "Views from ads", (v) => fmt(v)],
  ["video_views_3s", "3-second views", (v) => fmt(v)],
  ["watch_time_s", "Watch time", (v) => (v >= 3600 ? `${(v / 3600).toFixed(1)} h` : `${Math.round(v / 60)} min`)],
  ["engagements", "Engagements", (v) => fmt(v)],
  ["reach", "Reach", (v) => fmt(v)],
  ["likes", "Likes", (v) => fmt(v)],
  ["comments", "Comments", (v) => fmt(v)],
  ["shares", "Shares", (v) => fmt(v)],
  ["follows", "New follows", (v) => fmt(v)],
  ["subscribers_gained", "Subscribers gained", (v) => fmt(v)],
  ["followers", "Followers", (v) => fmt(v)],
  ["posts", "Posts", (v) => fmt(v)],
  ["our_films", "Films we posted", (v) => fmt(v)],
  ["our_posts", "Text posts we posted", (v) => fmt(v)],
];
const n = (d: AccountDay, k: string) => (typeof d[k] === "number" ? (d[k] as number) : undefined);
const fmt = (v: number) => Math.round(v).toLocaleString("en-US");
const change = (a?: number, b?: number) => (a == null || !b ? null : ((a - b) / b) * 100);

export default function AccountStats({ acc }: { acc?: AccountDaily }) {
  const plats = Object.entries(acc ?? {}).filter(([, v]) => Object.keys(v.last).some((k) => !k.startsWith("our_")));
  if (!plats.length) return null;
  return (
    <section>
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">Accounts · last 30 days</h2>
      <p className="mb-3 text-xs text-muted">Each platform&apos;s own account numbers, the same ones its dashboard shows, pulled every day. Small number = the 30 days before.</p>
      <div className="space-y-4">
        {plats.map(([p, v]) => (
          <div key={p} className="rounded-2xl border border-line bg-panel p-4">
            <h3 className="mb-2 font-semibold">{NAME[p] ?? p}</h3>
            {v.signals.length > 0 && (
              <ul className="mb-3 list-disc space-y-0.5 pl-5 text-sm">
                {v.signals.map((s) => <li key={s}>{s}</li>)}
              </ul>
            )}
            <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-8">
              {TILES.filter(([k]) => v.last[k] != null).map(([k, label, f]) => {
                const c = k === "followers" ? null : change(v.last[k], v.prev[k]);
                return (
                  <div key={k} className="rounded-xl bg-panel-2 px-3 py-2">
                    <div className="text-[11px] text-muted">{label}</div>
                    <div className="text-lg font-semibold tabular-nums">{f(v.last[k])}</div>
                    {v.prev[k] != null && k !== "followers" && (
                      <div className="text-[11px] tabular-nums text-muted">
                        {f(v.prev[k])}{c != null && Math.abs(c) < 10000 ? ` · ${c > 0 ? "+" : ""}${c.toFixed(0)}%` : ""}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            {v.daily.some((d) => n(d, "views")) ? <DailyChart days={v.daily} /> : <p className="text-xs text-muted">No views in these 30 days, so no chart.</p>}
          </div>
        ))}
      </div>
    </section>
  );
}

/** Views per day as stacked bars (organic, then from ads on top when the platform splits them), and a strip of the
 *  day's posts under the same x positions. Hover a day for its numbers. */
function DailyChart({ days }: { days: AccountDay[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const split = days.some((d) => n(d, "views_paid") != null);
  const postsKey = days.some((d) => n(d, "posts") != null) ? "posts" : "our_films";
  const W = 720, H = 170, L = 36, R = 712, T = 10, B = 130, STRIP = 152;
  const max = Math.max(10, ...days.map((d) => n(d, "views") ?? 0));
  const step = (R - L) / days.length, bw = Math.max(3, step - 2);
  const y = (v: number) => B - (v / max) * (B - T);
  const ticks = [0, Math.round(max / 2), max];
  const h = hover != null ? days[hover] : null;
  return (
    <figure>
      <div className="mb-1 flex flex-wrap gap-3 text-[11px] text-muted">
        <span className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-sm bg-rise" />{split ? "Organic views" : "Views"}</span>
        {split && <span className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-sm bg-muted/50" />Views from ads</span>}
        <span className="flex items-center gap-1"><i className="inline-block h-2.5 w-2.5 rounded-full bg-accent" />{postsKey === "posts" ? "Posts that day" : "Films we posted"}</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Views per day with posts per day" onMouseLeave={() => setHover(null)}>
        {ticks.map((v) => (
          <g key={v}>
            <line x1={L} x2={R} y1={y(v)} y2={y(v)} stroke="var(--color-line)" strokeDasharray={v ? "2 3" : undefined} />
            <text x={L - 5} y={y(v) + 3} textAnchor="end" fontSize="9" fill="var(--color-muted)">{fmt(v)}</text>
          </g>
        ))}
        {days.map((d, i) => {
          const x = L + i * step + (step - bw) / 2;
          const total = n(d, "views") ?? 0;
          const org = split ? (n(d, "views_organic") ?? 0) : total;
          const paid = split ? (n(d, "views_paid") ?? 0) : 0;
          const cnt = n(d, postsKey) ?? 0;
          return (
            <g key={d.date} onMouseEnter={() => setHover(i)}>
              <rect x={L + i * step} y={T} width={step} height={STRIP + 10 - T} fill="transparent" />
              {org > 0 && <rect x={x} y={y(org)} width={bw} height={B - y(org)} rx="2" fill="var(--color-rise)" opacity={hover === i ? 1 : 0.85} />}
              {paid > 0 && <rect x={x} y={y(org + paid) } width={bw} height={Math.max(0, y(org) - y(org + paid) - 2)} rx="2" fill="var(--color-muted)" opacity={hover === i ? 0.7 : 0.45} />}
              {Array.from({ length: Math.min(cnt, 4) }).map((_, k) => (
                <circle key={k} cx={x + bw / 2} cy={STRIP - k * 9} r="3.5" fill="var(--color-accent)" />
              ))}
            </g>
          );
        })}
        {[0, Math.floor(days.length / 2), days.length - 1].map((i) => days[i] && (
          <text key={i} x={L + i * step + step / 2} y={H - 2} textAnchor="middle" fontSize="9" fill="var(--color-muted)">{days[i].date.slice(5)}</text>
        ))}
      </svg>
      <figcaption className="mt-1 min-h-[1.25rem] text-[11px] tabular-nums text-muted">
        {h ? (
          <>
            <b className="text-text">{h.date}</b>: {fmt(n(h, "views") ?? 0)} views
            {split && <> ({fmt(n(h, "views_organic") ?? 0)} organic, {fmt(n(h, "views_paid") ?? 0)} from ads)</>}
            {n(h, "video_views_3s") != null && <>, {fmt(n(h, "video_views_3s") ?? 0)} 3-s views</>}
            {n(h, "watch_time_s") != null && <>, {Math.round((n(h, "watch_time_s") ?? 0) / 60)} min watched</>}
            {n(h, "engagements") != null && <>, {fmt(n(h, "engagements") ?? 0)} engagements</>}
            , {fmt(n(h, postsKey) ?? 0)} {postsKey === "posts" ? "posts" : "films"}
          </>
        ) : "Hover a day for its numbers."}
      </figcaption>
    </figure>
  );
}
