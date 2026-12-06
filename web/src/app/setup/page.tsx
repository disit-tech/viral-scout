import { isLocal, loadKeyCatalog } from "@/lib/data";
import SetupKeys from "@/components/SetupKeys";
import KeyCatalog from "@/components/KeyCatalog";
import BusinessKeys from "@/components/BusinessKeys";
import UsageStats from "@/components/UsageStats";
import StorageSettings from "@/components/StorageSettings";

export const metadata = { title: "Setup" };
export const dynamic = "force-dynamic";

export default async function Setup() {
  const catalog = isLocal ? [] : await loadKeyCatalog();
  return (
    <div className="max-w-4xl">
      <h1 className="text-2xl font-bold tracking-tight">Setup</h1>
      <p className="mt-1 text-sm text-muted">
        API keys unlock more sources. Everything is optional; a missing key just skips that source. Keys are saved to
        <code className="mx-1 text-text">.env</code> in the repo on this PC (git-ignored). Secrets are never shown in full;
        actor ids and settings are. <span className="text-text">Test</span> never starts a paid run: on an actor it only looks
        it up, and on <code className="text-text">APIFY_TOKEN</code> it shows the plan and this cycle&apos;s spend.
      </p>
      {isLocal && (
        <nav className="mt-4 flex gap-4 text-sm">
          <a href="#per-business" className="text-accent hover:underline">Per business</a>
          <a href="#general" className="text-accent hover:underline">General (all businesses)</a>
          <a href="#storage" className="text-accent hover:underline">Storage</a>
          <a href="#usage-stats" className="text-accent hover:underline">Usage stats</a>
        </nav>
      )}
      {isLocal ? (
        <div className="mt-6 space-y-12">
          <BusinessKeys />
          <section id="general">
            <h2 className="text-xl font-semibold">General: shared by every business</h2>
            <p className="mt-1 text-sm text-muted">
              The developer apps (Meta, Google, TikTok, LinkedIn), the services (Apify, Google Places, the YouTube Data API key, the ideas
              bot) and the tools. Made once, used by all businesses. The <b className="text-text">Connect accounts</b> sign-ins here also set the
              <b className="text-text"> shared default</b> accounts: used by any business that hasn&apos;t signed in on its own (see Per business).
            </p>
            <SetupKeys />
          </section>
          <StorageSettings />
          <UsageStats />
        </div>
      ) : catalog.length ? (
        <KeyCatalog keys={catalog} />
      ) : (
        <div className="mt-6 rounded-xl border border-dashed border-line p-8 text-center text-muted">
          Keys can only be managed on the local dashboard (<code className="text-text">cd web &amp;&amp; npm run dev</code>), never on the published site.
        </div>
      )}
    </div>
  );
}
