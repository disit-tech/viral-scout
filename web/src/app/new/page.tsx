import { isLocal } from "@/lib/data";
import { TerminalHint } from "@/components/RunButton";
import NewProject from "@/components/NewProject";

export const metadata = { title: "New business" };
export const dynamic = "force-dynamic";

export default function NewPage() {
  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-bold tracking-tight">New business</h1>
      <p className="mt-1 text-sm text-muted">
        <b className="text-text">New business</b>: an ongoing profile that reports into an Obsidian project and gets the
        weekly runs. <b className="text-text">Quick research</b>: a one-off look at a topic (a <code>research-…</code> profile,
        reports in the repo). Either way, describe it and add a few search phrases: Viral Scout writes the profile
        (hashtags, topic filter and spam rules derived from your phrases) and starts the first run, 3–8 minutes. Add
        competitors, ads and search demand afterwards in the business&apos;s Settings. The first run includes TikTok
        through Apify (paid) when an Apify token is set.
      </p>
      {isLocal ? <NewProject /> : (
        <div className="mt-6 rounded-xl border border-dashed border-line p-8 text-center text-muted">
          <p>Runs happen on your PC: open the local dashboard there, where this page has the form.</p>
          <div className="mt-3"><TerminalHint prefix="or on your PC, in a terminal" command={'python -m viral_scout new <name> --keywords "a; b" --run'} /></div>
        </div>
      )}
    </div>
  );
}
