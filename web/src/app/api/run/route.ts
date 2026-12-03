import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse, type NextRequest } from "next/server";
import { REPO, localOnly, startDetached } from "@/lib/cli";

export const dynamic = "force-dynamic";

/** Jobs the dashboard's Run buttons start. Free ones start on a click; PAID ones (Apify credits: the ads scout, search
 *  demand) only with `confirm: true`, which the button sends after the user confirms the cost. */
const JOBS: Record<string, (p: string, status: string) => string[]> = {
  videos: (p, s) => ["run", p, "--free", "--quiet", "--status-file", s],          // YouTube + re-checks, no Apify
  "ads-rescore": (p, s) => ["ads", p, "--rescore", "--quiet", "--status-file", s],  // re-filter/score the last ads run
  perf: (p, s) => ["perf", p, "--quiet", "--status-file", s],                       // own videos and ads: official APIs only
  "videos-full": (p, s) => ["run", p, "--quiet", "--status-file", s],              // PAID: YouTube + TikTok via Apify
  ads: (p, s) => ["ads", p, "--quiet", "--status-file", s],                         // PAID: competitors' ads via Apify
  demand: (p, s) => ["demand", p, "--quiet", "--status-file", s],                   // PAID: Google Trends via Apify
};
const PAID = new Set(["videos-full", "ads", "demand"]);
const statusFile = (p: string, job: string) => path.join(REPO, "data", "jobs", `${p}-${job}.json`);
const ok = (p: string, job: string) => /^[\w.-]+$/.test(p) && job in JOBS;

export async function GET(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const p = req.nextUrl.searchParams.get("profile") ?? "", job = req.nextUrl.searchParams.get("job") ?? "";
  if (!ok(p, job)) return NextResponse.json({ ok: false }, { status: 400 });
  try {
    return NextResponse.json({ ok: true, job: JSON.parse(await readFile(statusFile(p, job), "utf-8")) });
  } catch {
    return NextResponse.json({ ok: true, job: null });
  }
}

export async function POST(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const b = await req.json().catch(() => ({}));
  const p = String(b.profile ?? ""), job = String(b.job ?? "");
  if (!ok(p, job)) return NextResponse.json({ ok: false, output: "unknown job" }, { status: 400 });
  if (PAID.has(job) && b.confirm !== true) return NextResponse.json({ ok: false, output: "this run costs Apify credits: confirm first" }, { status: 400 });
  try {
    const cur = JSON.parse(await readFile(statusFile(p, job), "utf-8"));
    const fresh = Date.now() - new Date(cur.updated).getTime() < 30 * 60_000;
    if (cur.status === "running" && fresh) return NextResponse.json({ ok: true, already: true });
  } catch { /* no earlier job */ }
  startDetached(JOBS[job](p, statusFile(p, job)));
  return NextResponse.json({ ok: true });
}
