"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

/** Section navigation shared by every page of one business (app/p/[name]/layout.tsx): departments in the order the
 *  work goes, split by whose content it is: Market research (what others do) → Organic (your posts, from idea to how
 *  they did) → Paid ads (your ads, from campaign to whether they pay) → Setup. Each department holds its own numbers,
 *  so there is no separate "analytics" to look for. A department with more than one
 *  page shows its pages as a second row. URLs are unchanged. */
type Page = { key: string; label: string; href: string; match: (p: string) => boolean; hint: string };
type Dept = { key: string; label: string; hint: string; pages: Page[] };

export default function BusinessNav({ name, counts, runningAds = 0 }: { name: string; counts: Partial<Record<string, string>>; runningAds?: number }) {
  const path = usePathname() ?? "";
  const base = `/p/${encodeURIComponent(name)}`;
  const at = (seg: string, ...alt: string[]) => (p: string) => [seg, ...alt].some((s) => p.startsWith(`${base}/${s}`));
  const page = (key: string, label: string, hint: string, ...alt: string[]): Page =>
    ({ key, label, hint, href: `${base}/${key}`, match: at(key, ...alt) });

  const depts: Dept[] = [
    { key: "overview", label: "Overview", hint: "the business at a glance", pages: [
      { key: "overview", label: "Overview", hint: "", href: base, match: (p) => p === base || p === `${base}/` }] },
    { key: "market", label: "Market research", hint: "what others do: competitors' videos and ads, what people search for", pages: [
      page("videos", "Viral videos", "outlier videos on the topic, hooks and transcripts", "v/"),
      page("ads", "Competitors' ads", "their long-running ads, offers and angles", "a/"),
      page("demand", "Search demand", "what people search for, by season"),
      page("runs", "Scout runs", "when the scout ran and what it found"),
    ] },
    { key: "organic", label: "Organic", hint: "your own reels, shorts and TikToks: how they did, ideas, posting", pages: [
      { key: "performance", label: "Video performance", hint: "your videos: views, hook rate, watch time, retention",
        href: `${base}/performance`, match: (p) => p.startsWith(`${base}/performance`) && !p.startsWith(`${base}/performance/ads`) },
      page("swipe", "Ideas & swipe file", "saved references and ideas"),
      page("posting", "Posting", "the publishing plan and what went out"),
    ] },
    { key: "paid", label: "Paid ads", hint: "your own ads: campaigns, how each ad does, whether they pay", pages: [
      // Two questions, each number on one page only (Ad diagnosis merged into Campaigns, owner 2026-12-02) (owner 2026-12-02: "why duplicated?").
      page("paid", "Campaigns", "What's running, spend against the cap, and for every ad: keep or pause, its numbers, what's wrong with it."),
      page("economics", "Profit & planning", "Do the ads pay? Cost-per-lead limits, profit per job, and the budget for the jobs you want."),
    ] },
    { key: "settings", label: "Settings", hint: "this business's profile, keys and connections", pages: [
      page("settings", "Profile", "what the scout searches, the business, the paid block"),
      page("keys", "Keys", "API keys and connections"),
    ] },
  ];

  const active = depts.find((d) => d.pages.some((p) => p.match(path))) ?? depts[0];
  const sum = (d: Dept) => d.pages.reduce((s, p) => s + (Number(counts[p.key]) || 0), 0);

  return (
    <nav className="mb-5">
      <div className="flex gap-1 overflow-x-auto overflow-y-hidden border-b border-line">
        {depts.map((d) => {
          const on = d === active;
          const total = sum(d);
          return (
            <Link key={d.key} href={d.pages[0].href} title={d.hint}
              className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium transition ${on ? "border-accent text-text" : "border-transparent text-muted hover:text-text"}`}>
              {d.key === "settings" && <span aria-hidden className="mr-1">⚙</span>}
              {d.label}
              {d.key === "paid" && (
                <span title={`${runningAds} ad${runningAds === 1 ? "" : "s"} running now (last pull)`}
                  className={`ml-1.5 inline-flex items-center gap-1 rounded-full px-1.5 text-[11px] font-normal ${runningAds > 0 ? "bg-above/15 text-above" : "bg-panel-2 text-muted"}`}>
                  {runningAds > 0 && <span aria-hidden className="h-1.5 w-1.5 rounded-full bg-above" />}
                  {runningAds} running
                </span>
              )}
              {total > 0 && !on && <span className="ml-1.5 rounded-full bg-panel-2 px-1.5 text-[11px] font-normal text-muted">{total.toLocaleString("en-US")}</span>}
            </Link>
          );
        })}
      </div>
      {active.pages.length > 1 && (
        <div className="flex gap-1.5 overflow-x-auto pt-2">
          {active.pages.map((p) => {
            const on = p.match(path);
            return (
              <Link key={p.key} href={p.href} title={p.hint}
                className={`whitespace-nowrap rounded-full px-3 py-1 text-[13px] transition ${on ? "bg-accent/15 text-accent ring-1 ring-accent/40" : "text-muted hover:bg-panel-2 hover:text-text"}`}>
                {p.label}
                {counts[p.key] && <span className="ml-1.5 text-[11px] opacity-70">{counts[p.key]}</span>}
              </Link>
            );
          })}
        </div>
      )}
      {active.key === "paid" && (() => {
        const cur = active.pages.find((p) => p.match(path));
        return cur?.hint ? <p className="pt-1.5 text-xs text-muted">{cur.hint}</p> : null;
      })()}
    </nav>
  );
}
