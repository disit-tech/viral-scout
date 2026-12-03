import { notFound } from "next/navigation";
import { isLocal, loadProfile, profileNames } from "@/lib/data";
import { loadPaid, type Paid } from "@/lib/paid";
import { loadPerf } from "@/lib/perf";
import type { AdDiag } from "@/lib/paid-format";
import PaidView from "@/components/PaidView";

export async function generateStaticParams() {
  return (await profileNames()).map((name) => ({ name }));
}

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  return { title: `Paid ads · ${(await params).name}` };
}

const empty = (name: string): Paid => ({
  profile: name, cap: 0, platforms: ["meta", "google", "tiktok"], accounts: {}, brief: {}, snapshot: null,
  month: { spent: 0, running: 0, projected: 0, days_left: 0, check: "not pulled yet", rows: [] }, log: [],
});

export default async function PaidPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  const [paid, profile, perf] = await Promise.all([loadPaid(name), loadProfile(name), loadPerf(name)]);
  if (!paid && !profile) notFound();
  // Each ad's 28-day diagnosis goes into its card here (there is no separate Ad diagnosis page any more).
  const diag: Record<string, AdDiag> = {};
  for (const r of perf?.records ?? []) {
    if (r.kind !== "paid") continue;
    const p = r.diagnosis.problem;
    diag[r.id] = {
      problem: p ? { title: p.title, evidence: p.evidence, investigate: p.investigate } : null,
      fatigue: r.fatigue?.detected ? `frequency ${r.fatigue.frequency[0]} → ${r.fatigue.frequency[1]}, click rate ${r.fatigue.ctr[0]}% → ${r.fatigue.ctr[1]}%` : null,
      impressions: r.impressions ?? 0, through: (r as { date_stop?: string }).date_stop ?? null,
      curve: r.curve, curve_summary: r.curve_summary || null, duration: r.duration, platform: r.platform,
    };
  }
  return <PaidView paid={paid ?? empty(name)} local={isLocal} diag={diag} />;
}
