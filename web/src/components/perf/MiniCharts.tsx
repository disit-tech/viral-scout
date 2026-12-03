/** Charts for cards whose platform gives no retention curve: drawn only from numbers the platform reports, and
 *  labelled with what they are. */
import type { PerfRecord } from "@/lib/perf";

const pct = (v: number) => `${v.toFixed(v < 10 ? 1 : 0)}%`;

/** Instagram reels: the API gives the skip rate (left within ~3 s) and the average watch time, not a curve. A step
 *  chart of who stayed past 3 s, with the average watch time marked; the length isn't in the API, so the time axis
 *  runs to about twice the average watch. */
export function SkipChart({ r }: { r: PerfRecord }) {
  const skip = r.skip_rate_given ?? 0, avg = r.avg_watch_time ?? 0;
  const stayed = 100 - skip;
  const W = 320, H = 120, L = 34, R = 310, T = 10, B = 96;
  const end = Math.max(6, Math.ceil((avg || 6) * 2));
  const x = (s: number) => L + (s / end) * (R - L), y = (v: number) => B - (v / 100) * (B - T);
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`${pct(stayed)} stayed past 3 s; average watch ${avg.toFixed(1)} s`}>
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={L} x2={R} y1={y(v)} y2={y(v)} stroke="var(--color-line)" strokeDasharray={v ? "2 3" : undefined} />
            <text x={L - 5} y={y(v) + 3} textAnchor="end" fontSize="9" fill="var(--color-muted)">{v}%</text>
          </g>
        ))}
        <rect x={L} y={y(100)} width={x(3) - L} height={B - y(100)} fill="var(--color-mega)" opacity="0.12" />
        <text x={(L + x(3)) / 2} y={T + 10} textAnchor="middle" fontSize="9" fill="var(--color-text)">−{pct(skip)}</text>
        <path d={`M${L},${y(100)} L${x(3)},${y(100)} L${x(3)},${y(stayed)} L${R},${y(stayed)}`} fill="none" stroke="var(--color-rise)" strokeWidth="2" strokeDasharray="5 3" />
        {avg > 0 && (
          <g>
            <line x1={x(avg)} x2={x(avg)} y1={T} y2={B} stroke="var(--color-accent)" strokeWidth="1.5" />
            <text x={x(avg) + 3} y={T + 10} fontSize="9" fill="var(--color-accent)">avg watch {avg.toFixed(1)} s</text>
          </g>
        )}
        {[0, 3, Math.round(end / 2), end].map((s) => <text key={s} x={x(s)} y={B + 14} textAnchor="middle" fontSize="9" fill="var(--color-muted)">{s} s</text>)}
      </svg>
      <figcaption className="mt-1 text-[11px] text-muted">
        Instagram gives no retention curve: {pct(skip)} skipped in the first ~3 s, {pct(stayed)} stayed; the average view lasted {avg.toFixed(1)} s.
        After 3 s the line is flat because Instagram doesn&apos;t say when the rest left.
      </figcaption>
    </figure>
  );
}

/** Photo and text ads (no video to watch): the funnel they're judged on, impressions → link clicks → page views →
 *  leads, with the share kept at each step. Bars on a log scale so 2 clicks still show next to 90 impressions. */
export function AdFunnel({ r }: { r: PerfRecord }) {
  const steps = [
    { k: "Impressions", v: r.impressions ?? 0 },
    { k: "Link clicks", v: r.link_clicks ?? 0 },
    { k: "Page views", v: r.landing_page_views ?? 0 },
    { k: (r.purchases ?? 0) > 0 ? "Purchases" : "Leads", v: (r.purchases ?? 0) > 0 ? r.purchases ?? 0 : r.leads ?? 0 },
  ];
  const top = Math.log10(Math.max(10, steps[0].v) + 1);
  return (
    <figure>
      <div className="space-y-1">
        {steps.map((s, i) => {
          const prev = i ? steps[i - 1].v : 0;
          return (
            <div key={s.k} className="grid grid-cols-[5.5rem_1fr_5.5rem] items-center gap-2 text-[11px]">
              <span className="text-muted">{s.k}</span>
              <div className="h-3 overflow-hidden rounded bg-panel-2">
                <div className="h-full rounded bg-rise/70" style={{ width: `${s.v > 0 ? Math.max(2, (Math.log10(s.v + 1) / top) * 100) : 0}%` }} />
              </div>
              <span className="tabular-nums"><b>{s.v.toLocaleString("en-US")}</b>{i > 0 && prev > 0 ? <span className="text-muted"> · {pct((s.v / prev) * 100)}</span> : null}</span>
            </div>
          );
        })}
      </div>
      <figcaption className="mt-1 text-[11px] text-muted">A photo ad has no video to watch through, so it&apos;s judged on this funnel (share kept from the step before; log scale).</figcaption>
    </figure>
  );
}
