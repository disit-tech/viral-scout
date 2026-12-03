import { isLocal, loadIndex, loadProfile } from "@/lib/data";
import { TerminalHint } from "@/components/RunButton";
import CheckVideo from "@/components/CheckVideo";
import type { Check } from "@/lib/types";
import SetupNeeds from "@/components/SetupNeeds";

export const metadata = { title: "Check a video" };
export const dynamic = "force-dynamic";

export default async function CheckPage() {
  const { profiles } = await loadIndex();
  const past: (Check & { profile: string })[] = [];
  for (const p of profiles) {
    const d = await loadProfile(p.name);
    for (const c of d?.checks ?? []) past.push({ ...c, profile: p.name });
  }
  past.sort((a, b) => b.checked.localeCompare(a.checked));
  return (
    <div className="max-w-5xl">
      <h1 className="text-2xl font-bold tracking-tight">Check a video before you post</h1>
      <p className="mt-1 text-sm text-muted">
        For <b>your own</b> draft videos. It measures format, loudness, peaks, silences, cuts and pacing, pattern
        interrupts, how fast the talking starts and whether there&apos;s a call to action, then saves frames so the AI step
        can score the 20 criteria (100 points).
      </p>
      {isLocal && <div className="mt-4"><SetupNeeds tools={["ffmpeg"]} title="Check a video needs" /></div>}
      {isLocal ? <CheckVideo profiles={profiles.map((p) => p.name)} past={past} /> : (
        <div className="mt-6 rounded-xl border border-dashed border-line p-8 text-center text-muted">
          <p>Checks run on your PC: open the local dashboard there, where this page has the upload.</p>
          <div className="mt-3"><TerminalHint prefix="or on your PC, in a terminal" command="python -m viral_scout check <profile> <video-file>" /></div>
        </div>
      )}
    </div>
  );
}
