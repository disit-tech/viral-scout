import Link from "next/link";
import { loadIndex } from "@/lib/data";
import { num } from "@/lib/format";
import { loadPaid, type Paid } from "@/lib/paid";
import BusinessNav from "@/components/BusinessNav";

/** Every page of one business: its name and the section tabs (Overview · Videos · Ads · Demand · Performance · Settings). */
export default async function BusinessLayout({ children, params }: { children: React.ReactNode; params: Promise<{ name: string }> }) {
  const { name } = await params;
  const [index, paid] = await Promise.all([loadIndex(), loadPaid(name)]);
  const entry = index.profiles.find((p) => p.name === name);
  const title = entry?.display_name || name;
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div className="min-w-0">
          <Link href="/" className="text-xs text-muted hover:text-text">← All businesses</Link>
          <h1 className="mt-1 text-2xl font-bold tracking-tight">
            {title}
            {title !== name && <span className="ml-2 align-middle font-mono text-xs font-normal text-muted">{name}</span>}
          </h1>
        </div>
      </div>
      <BusinessNav name={name} counts={{
        videos: entry ? num(entry.posts) : undefined,
        ads: entry?.ads ? num(entry.ads) : undefined,
        swipe: entry?.saved ? num(entry.saved) : undefined,
      }} runningAds={runningAds(paid)} />
      {children}
    </div>
  );
}

/** Ads delivering right now, from the last `paid pull`: running ads inside running campaigns, on every platform.
 *  A running campaign the snapshot lists no ads for (manual rows, Google) counts as one. */
function runningAds(paid: Paid | null): number {
  let n = 0;
  for (const acc of Object.values(paid?.snapshot?.platforms ?? {}))
    for (const c of acc?.campaigns ?? []) {
      if (!c.running) continue;
      n += c.ads?.length ? c.ads.filter((a) => a.running).length : 1;
    }
  return n;
}
