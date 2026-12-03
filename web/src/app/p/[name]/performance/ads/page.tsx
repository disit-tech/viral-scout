import { notFound } from "next/navigation";
import { isLocal, loadProfile, profileNames } from "@/lib/data";
import { emptyPerf as empty, loadPerf, perfNames } from "@/lib/perf";
import PerformanceView from "@/components/perf/PerformanceView";

export async function generateStaticParams() {
  const names = new Set([...(await profileNames()), ...(await perfNames())]);
  return Array.from(names).map((name) => ({ name }));
}

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  return { title: `Ad performance · ${(await params).name}` };
}

/** Paid ads → Ad performance: the paid half of Your performance (hook rate, ThruPlays, CTR, CPA per ad). */
export default async function AdPerformancePage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  const perf = await loadPerf(name);
  if (!perf && !(await loadProfile(name))) notFound();
  return <PerformanceView perf={perf ?? empty(name)} local={isLocal} fixed="paid" />;
}
