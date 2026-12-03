import { redirect } from "next/navigation";
import { profileNames } from "@/lib/data";

export async function generateStaticParams() {
  return (await profileNames()).map((name) => ({ name }));
}

/** Ad diagnosis was merged into Campaigns (2026-12-02): each ad's 28-day diagnosis sits in its card there. */
export default async function AdPerformancePage({ params }: { params: Promise<{ name: string }> }) {
  redirect(`/p/${(await params).name}/paid`);
}
