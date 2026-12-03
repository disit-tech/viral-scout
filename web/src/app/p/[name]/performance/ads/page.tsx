import { notFound } from "next/navigation";
import { isLocal, loadProfile, profileNames } from "@/lib/data";
import { emptyPerf as empty, loadPerf, perfNames } from "@/lib/perf";
import PerformanceView from "@/components/perf/PerformanceView";

export async function generateStaticParams() {
  const names = new Set([...(await profileNames()), ...(await perfNames())]);
  return Array.from(names).map((name) => ({ name }));
}

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  return { title: `Ad diagnosis · ${(await params).name}` };
}

/** Paid ads → Ad diagnosis: why each ad works or not over the last 28 days (funnel, video retention, what to test). */
export default async function AdPerformancePage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  const perf = await loadPerf(name);
  if (!perf && !(await loadProfile(name))) notFound();
  return <PerformanceView perf={perf ?? empty(name)} local={isLocal} fixed="paid" />;
}
