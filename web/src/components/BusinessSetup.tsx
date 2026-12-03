"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

type Src = "own" | "shared" | "none";
type Biz = {
  profile: string; label?: string; error?: string;
  meta_login?: Src; meta_login_expires?: string;
  channels?: Record<string, Src>;
  ads?: Record<"meta" | "google" | "tiktok", { account: string; token: Src }>;
  own_keys?: string[]; env_file?: string;
};
type Posting = {
  keys: Record<string, { connected: boolean; missing: string[]; expires?: string }>;
  prereqs: Record<string, boolean>;
  handles: Record<string, string>;
  error?: string;
};
type Msg = { ok: boolean; text: string } | null;

const btn = "rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-ink hover:opacity-90 disabled:opacity-40";
const ghost = "rounded-lg border border-line px-3 py-1.5 text-sm hover:border-accent disabled:opacity-40";
const field = "w-full rounded-lg border border-line bg-panel-2 px-2 py-1.5 text-sm";

function Badge({ s, own = "own sign-in", shared = "shared default", none = "not connected" }: { s: Src; own?: string; shared?: string; none?: string }) {
  const [txt, cls] = s === "own" ? [`✅ ${own}`, "bg-above text-ink"] : s === "shared" ? [`↪ ${shared}`, "bg-panel-2 text-text"] : [`⚪ ${none}`, "bg-panel-2 text-muted"];
  return <span className={`rounded-full px-2 py-0.5 text-[11px] ${cls}`}>{txt}</span>;
}

function Card({ id, title, badge, children }: { id: string; title: string; badge?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section id={id} className="space-y-2 rounded-2xl border border-line bg-panel p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2"><h2 className="font-semibold">{title}</h2>{badge}</div>
      {children}
    </section>
  );
}

/** "Needs X first": each key links to its row on the Setup page (it scrolls there and flashes), plus how to make the app. */
function Need({ keys, how }: { keys: string[]; how: string }) {
  return (
    <p className="text-xs text-mega">
      Needs{" "}
      {keys.map((k, i) => (
        <span key={k}>{i ? " and " : ""}<Link href={`/setup#key-${k}`} className="underline hover:text-text">{k}</Link></span>
      ))}{" "}
      on Setup → General first.{" "}
      <Link href={`/setup#key-${keys[0]}`} className="rounded border border-mega/50 px-1.5 py-0.5 no-underline hover:bg-mega/10">Go to Setup →</Link>{" "}
      <Link href={how} className="text-accent underline">How to make the app</Link>
    </p>
  );
}

const posting = (body: object) =>
  fetch("/api/posting", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
    .then((r) => r.json()).catch(() => ({ ok: false, output: "request failed" }));

/** /p/<business>/keys: every account of ONE business, each with its own connect button. Keys land in
 *  data/publish/<business>/keys.env (the business's own) or the profile (ad account ids); values are never shown. */
export default function BusinessSetup({ profile }: { profile: string }) {
  const [biz, setBiz] = useState<Biz | null>(null);
  const [st, setSt] = useState<Posting | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<Msg>(null);
  const [link, setLink] = useState("");
  const [page, setPage] = useState("");
  const [org, setOrg] = useState("");
  const [thToken, setThToken] = useState("");
  const [acc, setAcc] = useState<Record<"meta" | "google" | "tiktok", string>>({ meta: "", google: "", tiktok: "" });

  const load = useCallback(async () => {
    const [a, b] = await Promise.all([
      fetch(`/api/keys?businesses=1&profile=${encodeURIComponent(profile)}`).then((r) => r.json()).catch(() => ({ ok: false })),
      fetch(`/api/posting?profile=${encodeURIComponent(profile)}`).then((r) => r.json()).catch(() => ({ error: "request failed" })),
    ]);
    const one: Biz | undefined = a.ok ? a.businesses?.[0] : undefined;
    if (!one) setErr(a.output || "couldn't load this business");
    else {
      setBiz(one);
      setAcc({ meta: one.ads?.meta.account ?? "", google: one.ads?.google.account ?? "", tiktok: one.ads?.tiktok.account ?? "" });
    }
    setSt(b.error ? null : b);
    if (b.error) setErr(String(b.error));
  }, [profile]);
  useEffect(() => { load(); }, [load]);

  async function act(key: string, body: object) {
    setBusy(key); setMsg(null); setLink("");
    const r = await posting({ profile, ...body });
    setBusy("");
    if (r.url) setLink(String(r.url));
    setMsg({ ok: !!r.ok, text: String(r.output ?? "").trim().split("\n").filter(Boolean).slice(-4).join(" · ") || (r.ok ? "Done." : "Failed.") });
    window.scrollTo({ top: 0, behavior: "smooth" });
    load();
  }

  async function saveAccounts() {
    setBusy("acc"); setMsg(null);
    const g = await fetch(`/api/profile?profile=${encodeURIComponent(profile)}`).then((r) => r.json()).catch(() => ({}));
    const set: Record<string, string> = {};
    for (const k of ["meta", "google", "tiktok"] as const) {
      if ((acc[k] ?? "") !== (biz?.ads?.[k].account ?? "")) set[`paid.accounts.${k}`] = acc[k].trim();
    }
    if (set["paid.accounts.meta"] !== undefined) set["perf.meta_ad_account_id"] = acc.meta.trim().replace(/^act_/, "");
    if (!Object.keys(set).length) { setBusy(""); setMsg({ ok: true, text: "Nothing changed." }); return; }
    const r = await fetch("/api/profile", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ profile, base: g.base, set }) }).then((x) => x.json()).catch(() => ({ ok: false, error: "request failed" }));
    setBusy("");
    setMsg({ ok: r.ok, text: r.ok ? "Ad account ids saved in this business's profile." : String(r.error ?? "failed") });
    load();
  }

  if (err && !biz) return <div className="rounded-xl border border-dashed border-line p-6 text-sm text-mega">{err}</div>;
  if (!biz || !st) return <p className="text-sm text-muted">Loading…</p>;
  const ch = biz.channels ?? {};
  const on = (p: string) => st.keys[p]?.connected;
  const metaSrc = biz.meta_login ?? "none";

  return (
    <div className="max-w-3xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">Keys for {biz.label || biz.profile}</h1>
        <p className="mt-1 text-sm text-muted">
          This business&apos;s own accounts. Each sign-in below is saved for <b className="text-text">this business only</b>
          (<code>{biz.env_file?.replace(/\\/g, "/").split("/").slice(-3).join("/")}</code>) and wins over the shared default.
          The apps and services they need are on <Link href="/setup#general" className="text-accent underline">Setup → General</Link>.
        </p>
      </div>
      {msg && (
        <div className={`rounded-xl border p-3 text-sm ${msg.ok ? "border-above/50" : "border-mega/60 text-mega"}`}>
          {msg.text}
          {link && <div className="mt-1 break-all">No tab opened? <a className="text-accent underline" href={link} target="_blank" rel="noreferrer">Open the sign-in</a></div>}
        </div>
      )}

      <Card id="facebook-login" title="1. Facebook sign-in" badge={<Badge s={metaSrc} own="this business's own account" shared="the shared Facebook account" />}>
        <p className="text-muted">Which Facebook account this business&apos;s Instagram, Facebook Page and Meta ads come from.</p>
        <ul className="list-disc space-y-1 pl-5 text-muted">
          <li><b className="text-text">Same account as your other businesses:</b> nothing to do here; the shared sign-in is on{" "}
            <Link href="/setup#general" className="text-accent underline">Setup → Connect Meta</Link>.</li>
          <li><b className="text-text">A different Facebook account:</b> first give it a role on the Meta app (developers.facebook.com → the app → <b>App roles → Add People → Tester</b>, accept the invite). While the app is <b>Live</b>, switch it to Development for this sign-in, then back.</li>
        </ul>
        <button className={btn} disabled={!!busy || !st.prereqs.META_APP_ID} onClick={() => act("metalogin", { action: "connect-meta-login" })}>
          {busy === "metalogin" ? "Opening…" : metaSrc === "own" ? "Sign in again with this business's Facebook account" : "Sign in with another Facebook account"}
        </button>
        {!st.prereqs.META_APP_ID && <Need keys={["META_APP_ID", "META_APP_SECRET"]} how="/docs/setup#connect-meta" />}
      </Card>

      <Card id="meta-page" title="2. Instagram + Facebook Page" badge={<Badge s={on("facebook") ? "own" : "none"} own="connected" />}>
        <p className="text-muted">
          {on("instagram") ? "✅" : "⚪"} Instagram{st.handles.instagram ? ` (${st.handles.instagram})` : ""} · {on("facebook") ? "✅" : "⚪"} Facebook Page.
          Picks this business&apos;s Page from the Facebook sign-in above. Empty = the Page whose Instagram matches the profile; or type the Page name.
        </p>
        <div className="flex gap-2">
          <input className={field} placeholder="Page name or id (optional)" value={page} onChange={(e) => setPage(e.target.value)} />
          <button className={btn} disabled={!!busy || !st.prereqs.META_USER_TOKEN} onClick={() => act("meta", { action: "connect-meta", page })}>
            {busy === "meta" ? "Connecting…" : "Connect Page"}</button>
        </div>
        {ch.instagram === "shared" && !on("instagram") && <p className="text-xs text-muted">Reading (scouting, insights) uses the shared Instagram account until this is connected; posting needs it.</p>}
      </Card>

      <Card id="youtube" title="3. YouTube" badge={<Badge s={on("youtube") ? "own" : ch.youtube === "shared" ? "shared" : "none"} own="connected" />}>
        <p className="text-muted">Upload + comments + this channel&apos;s analytics. Sign in with the Google account that owns the channel; if it asks which channel (Brand Account), pick the business&apos;s.</p>
        <button className={btn} disabled={!!busy || !st.prereqs.GOOGLE_CLIENT} onClick={() => act("google", { action: "connect-google" })}>
          {busy === "google" ? "Opening…" : on("youtube") ? "Sign in again" : "Connect YouTube"}</button>
        {!st.prereqs.GOOGLE_CLIENT && <Need keys={["YT_OAUTH_CLIENT_ID", "YT_OAUTH_CLIENT_SECRET"]} how="/docs/setup#connect-google" />}
      </Card>

      <Card id="linkedin" title="4. LinkedIn" badge={<Badge s={on("linkedin") ? "own" : "none"} own={`connected${st.keys.linkedin?.expires ? ` · renew by ${st.keys.linkedin.expires}` : ""}`} />}>
        <p className="text-muted">Empty = posts as your profile; a company Page number (from linkedin.com/company/12345678/admin) posts as the Page.</p>
        <div className="flex gap-2">
          <input className={field} placeholder="Company Page number (optional)" value={org} onChange={(e) => setOrg(e.target.value)} />
          <button className={btn} disabled={!!busy || !(org.trim() ? st.prereqs.LINKEDIN_PAGE_CLIENT_ID : st.prereqs.LINKEDIN_CLIENT_ID)} onClick={() => act("li", { action: "connect-linkedin", org })}>
            {busy === "li" ? "Opening…" : "Connect LinkedIn"}</button>
        </div>
        {org.trim()
          ? !st.prereqs.LINKEDIN_PAGE_CLIENT_ID && <Need keys={["LINKEDIN_PAGE_CLIENT_ID", "LINKEDIN_PAGE_CLIENT_SECRET"]} how="/docs/publish-and-jobs#auto-mode" />
          : !st.prereqs.LINKEDIN_CLIENT_ID && <Need keys={["LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET"]} how="/docs/publish-and-jobs#auto-mode" />}
      </Card>

      <Card id="threads" title="5. Threads" badge={<Badge s={on("threads") ? "own" : "none"} own="connected" />}>
        <p className="text-muted">Meta app → use case <i>Access the Threads API</i> → add this business&apos;s Threads account as a Threads Tester (accept it in Threads → Settings → Account → Website permissions) → User Token Generator → paste the token here.</p>
        <div className="flex gap-2">
          <input className={field} type="password" placeholder="Threads token" value={thToken} onChange={(e) => setThToken(e.target.value)} />
          <button className={btn} disabled={!!busy || thToken.length < 20} onClick={() => { act("th", { action: "connect-threads", token: thToken }); setThToken(""); }}>
            {busy === "th" ? "Saving…" : "Save"}</button>
        </div>
      </Card>

      <Card id="tiktok" title="6. TikTok (drafts)" badge={<Badge s={on("tiktok") ? "own" : "none"} own="connected" />}>
        <p className="text-muted">Films land as drafts in this business&apos;s TikTok app. Log in with the business&apos;s TikTok account{st.handles.tiktok ? ` (${st.handles.tiktok})` : ""}; until TikTok approves the app, add it as a sandbox target user.</p>
        <button className={btn} disabled={!!busy || !st.prereqs.TIKTOK_POST_CLIENT_KEY} onClick={() => act("tt", { action: "connect-tiktok" })}>
          {busy === "tt" ? "Opening…" : "Connect TikTok"}</button>
        {!st.prereqs.TIKTOK_POST_CLIENT_KEY && <Need keys={["TIKTOK_POST_CLIENT_KEY", "TIKTOK_POST_CLIENT_SECRET"]} how="/docs/publish-and-jobs#auto-mode" />}
      </Card>

      <Card id="ad-accounts" title="7. Ad accounts">
        <p className="text-muted">Which ad accounts are this business&apos;s (one login can reach several). Saved in its profile. The token comes from this business&apos;s own sign-in, else the shared one.</p>
        <div className="grid gap-2 sm:grid-cols-3">
          {(["meta", "google", "tiktok"] as const).map((k) => (
            <label key={k} className="space-y-1">
              <span className="flex items-center gap-1.5">{k === "meta" ? "Meta ad account" : k === "google" ? "Google Ads customer id" : "TikTok advertiser id"}
                <Badge s={biz.ads?.[k].token ?? "none"} own="own token" shared="shared token" none="no token" /></span>
              <input className={field} value={acc[k]} placeholder={k === "meta" ? "1234567890" : k === "google" ? "123-456-7890" : "7001234567890"}
                onChange={(e) => setAcc({ ...acc, [k]: e.target.value })} />
            </label>
          ))}
        </div>
        <div className="flex items-center gap-3">
          <button className={btn} disabled={!!busy} onClick={saveAccounts}>{busy === "acc" ? "Saving…" : "Save ad accounts"}</button>
          <Link href={`/p/${profile}/paid`} className="text-accent underline">Paid ads page →</Link>
        </div>
      </Card>

      <section className="rounded-2xl border border-dashed border-line p-4 text-xs text-muted">
        Keys saved for this business: {biz.own_keys?.length ? biz.own_keys.map((k) => <code key={k} className="mr-1.5">{k}</code>) : "none yet (it uses the shared defaults)."}
        <button className={`${ghost} ml-2`} onClick={load}>Refresh</button>
      </section>
    </div>
  );
}
