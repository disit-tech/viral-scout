"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

type Src = "own" | "shared" | "none";
type Biz = {
  profile: string; label?: string; error?: string;
  meta_login?: Src; meta_login_expires?: string;
  channels?: Record<string, Src>;
  ads?: Record<"meta" | "google" | "tiktok", { account: string; token: Src }>;
};

const CHANNELS: [string, string][] = [
  ["instagram", "Instagram"], ["facebook", "Facebook Page"], ["youtube", "YouTube"],
  ["linkedin", "LinkedIn"], ["threads", "Threads"], ["tiktok", "TikTok"],
];
const ADS: [keyof NonNullable<Biz["ads"]>, string][] = [["meta", "Meta ads"], ["google", "Google Ads"], ["tiktok", "TikTok ads"]];

function Cell({ s, title }: { s: Src; title: string }) {
  const look = s === "own" ? ["✅", "own sign-in", "text-above"] : s === "shared" ? ["↪", "shared default", "text-muted"] : ["⚪", "not connected", "text-muted"];
  return <td className={`px-2 py-1.5 text-center ${look[2]}`} title={`${title}: ${look[1]}`}>{look[0]}</td>;
}

/** Setup → Per business: which accounts each business is connected to, and whether through its own sign-in
 *  (data/publish/<business>/keys.env) or the shared default in .env. Connecting happens on the business's pages. */
export default function BusinessKeys() {
  const [rows, setRows] = useState<Biz[] | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    fetch("/api/keys?businesses=1").then((r) => r.json())
      .then((d) => (d.ok ? setRows(d.businesses) : setErr(d.output || "couldn't load")))
      .catch(() => setErr("request failed"));
  }, []);

  return (
    <section id="per-business" className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold">Per business</h2>
        <p className="text-sm text-muted">
          Each business posts to and reads <b className="text-text">its own</b> accounts. Connect them on the business&apos;s own pages:{" "}
          <b className="text-text">Posting</b> (Instagram, Facebook Page, YouTube, LinkedIn, Threads, TikTok) and{" "}
          <b className="text-text">Paid ads</b> (ad account ids). Those keys go to <code>data/publish/&lt;business&gt;/keys.env</code> and win
          over the shared ones.
        </p>
        <p className="mt-1 text-sm text-muted">
          <b className="text-text">A different Facebook account for one business:</b> on its Posting page, <i>Sign in with another Facebook account</i>.
          That account needs a role on the Meta app first (developers.facebook.com → your app → App roles → Add People → Tester), because the
          app has no App Review. Google: any account can sign in (the app is published). TikTok: add the account as a sandbox target user
          until TikTok approves the app.
        </p>
        <p className="mt-1 text-xs text-muted">✅ own sign-in · ↪ shared default (the accounts of the Connect cards below; right only for the business they belong to) · ⚪ not connected</p>
      </div>
      {err && <p className="text-sm text-mega">{err}</p>}
      {!rows && !err && <p className="text-sm text-muted">Loading…</p>}
      {rows && (
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full text-sm">
            <thead className="bg-panel-2 text-xs text-muted">
              <tr>
                <th className="px-3 py-2 text-left">Business</th>
                <th className="px-2 py-2" title="Which Facebook account this business's Meta keys come from">Facebook sign-in</th>
                {CHANNELS.map(([, n]) => <th key={n} className="px-2 py-2">{n}</th>)}
                {ADS.map(([, n]) => <th key={n} className="px-2 py-2">{n}</th>)}
                <th className="px-3 py-2 text-left">Connect</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((b) => (
                <tr key={b.profile} className="border-t border-line">
                  <td className="px-3 py-1.5">
                    <Link href={`/p/${b.profile}`} className="font-medium hover:text-accent">{b.label || b.profile}</Link>
                    {b.error && <div className="text-xs text-mega">{b.error}</div>}
                  </td>
                  {b.error ? <td colSpan={1 + CHANNELS.length + ADS.length} /> : <>
                    <Cell s={b.meta_login ?? "none"} title="Facebook sign-in" />
                    {CHANNELS.map(([k, n]) => <Cell key={k} s={b.channels?.[k] ?? "none"} title={n} />)}
                    {ADS.map(([k, n]) => {
                      const a = b.ads?.[k];
                      const s: Src = !a?.account ? "none" : a.token;
                      return <td key={k} className={`px-2 py-1.5 text-center ${s === "own" ? "text-above" : "text-muted"}`}
                        title={a?.account ? `${n}: account ${a.account}, ${a.token === "own" ? "own sign-in" : a.token === "shared" ? "shared token" : "no token"}` : `${n}: no account id in the profile`}>
                        {s === "own" ? "✅" : s === "shared" ? "↪" : "⚪"}
                      </td>;
                    })}
                  </>}
                  <td className="px-3 py-1.5 whitespace-nowrap text-xs">
                    <Link href={`/p/${b.profile}/posting#accounts`} className="text-accent hover:underline">Posting</Link>
                    <span className="text-muted"> · </span>
                    <Link href={`/p/${b.profile}/paid`} className="text-accent hover:underline">Paid ads</Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
