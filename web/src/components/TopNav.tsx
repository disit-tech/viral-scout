"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import NavActivity from "@/components/NavActivity";

/** The site header's links in two groups: the work across every business on the left (businesses, the ideas board,
 *  search, checking a video), the system that runs it on the right (activity, schedule, bots, setup, docs), smaller.
 *  The current section is highlighted. Business pages have their own department navigation (BusinessNav). */
export default function TopNav({ local, badge }: { local: boolean; badge: { text: string; tone: string } }) {
  const path = usePathname() ?? "/";
  const on = (href: string) => (href === "/" ? path === "/" || path.startsWith("/p/") || path.startsWith("/new") : path.startsWith(href));
  const work = [
    { href: "/", label: "Businesses", title: "Every business and its pages" },
    ...(local ? [{ href: "/ideas", label: "Ideas board", title: "Every business's ideas and daily films: rate, comment, tag" }] : []),
    { href: "/search", label: "Search posts", title: "Search every post already collected" },
    { href: "/check", label: "Check a video", title: "Score one video link against the 5 tests" },
  ];
  const system = [
    ...(local ? [{ href: "/schedule", label: "Schedule", title: "Scheduled tasks in Task Scheduler" },
      { href: "/bots", label: "Bots", title: "Are the Telegram ideas and video bots connected?" }] : []),
    { href: "/setup", label: "Setup", title: "API keys and installs for every feature" },
    { href: "/docs", label: "Docs", title: "How everything works" },
  ];
  return (
    <>
      <nav aria-label="Work" className="flex min-w-0 gap-1 overflow-x-auto whitespace-nowrap text-sm sm:ml-4">
        {work.map((l) => (
          <Link key={l.href} href={l.href} title={l.title} aria-current={on(l.href) ? "page" : undefined}
            className={`rounded-md px-2.5 py-1 transition ${on(l.href) ? "bg-panel text-text ring-1 ring-line" : "text-muted hover:bg-panel hover:text-text"}`}>
            {l.label}
          </Link>
        ))}
      </nav>
      <nav aria-label="System" className="ml-auto hidden shrink-0 items-center gap-0.5 whitespace-nowrap text-xs md:flex">
        {local && (
          <span className={on("/activity") ? "rounded-md bg-panel ring-1 ring-line" : ""}><NavActivity local={local} /></span>
        )}
        {system.map((l) => (
          <Link key={l.href} href={l.href} title={l.title} aria-current={on(l.href) ? "page" : undefined}
            className={`rounded-md px-2 py-1 transition ${on(l.href) ? "bg-panel text-text ring-1 ring-line" : "text-muted hover:bg-panel hover:text-text"}`}>
            {l.label}
          </Link>
        ))}
        <span className={`ml-2 rounded-full border px-2.5 py-0.5 ${badge.tone}`}>{badge.text}</span>
      </nav>
      {/* small screens: the system links in one menu */}
      <details className="relative ml-auto md:hidden">
        <summary className="cursor-pointer list-none rounded-md px-2 py-1 text-sm text-muted hover:bg-panel hover:text-text">⋯</summary>
        <div className="absolute right-0 mt-1 flex w-44 flex-col rounded-lg border border-line bg-panel p-1 text-sm shadow-lg">
          {local && <Link href="/activity" className="rounded-md px-2 py-1 text-muted hover:bg-panel-2 hover:text-text">Activity</Link>}
          {system.map((l) => <Link key={l.href} href={l.href} className="rounded-md px-2 py-1 text-muted hover:bg-panel-2 hover:text-text">{l.label}</Link>)}
          <span className={`mt-1 rounded-full border px-2.5 py-0.5 text-center text-xs ${badge.tone}`}>{badge.text}</span>
        </div>
      </details>
    </>
  );
}
