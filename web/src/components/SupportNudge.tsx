"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";

const SEEN = "vs-support-pages";
const CLOSED = "vs-support-closed";

/** Public demo only: a small corner card ("Like it? Star it on GitHub ☕") after the visitor has opened a few pages.
 *  Never a modal, never on the first screen; once closed (or a link clicked) it never comes back in that browser. */
export default function SupportNudge() {
  const path = usePathname() ?? "/";
  const [show, setShow] = useState(false);

  useEffect(() => {
    try {
      if (localStorage.getItem(CLOSED)) return;
      const pages: string[] = JSON.parse(localStorage.getItem(SEEN) || "[]");
      if (!pages.includes(path)) pages.push(path);
      localStorage.setItem(SEEN, JSON.stringify(pages.slice(-10)));
      if (pages.length >= 3) setShow(true);
    } catch { /* storage blocked: never show */ }
  }, [path]);

  if (!show) return null;
  const close = () => { try { localStorage.setItem(CLOSED, "1"); } catch {} setShow(false); };
  return (
    <aside role="complementary" aria-label="Support viral-scout"
      className="fixed bottom-4 right-4 z-30 w-72 rounded-lg border border-line bg-panel p-3 text-sm shadow-lg">
      <button onClick={close} aria-label="Close" className="absolute right-2 top-1.5 text-muted hover:text-text">×</button>
      <p className="pr-4">Like it? viral-scout is open source.</p>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs">
        <a href="https://github.com/disit-tech/viral-scout" onClick={close} className="text-rise underline">⭐ Star on GitHub</a>
        <a href="https://buymeacoffee.com/disit" onClick={close} className="text-rise underline">☕ Buy me a coffee</a>
        <a href="https://t.me/disit_tech" onClick={close} className="text-rise underline">Telegram</a>
      </div>
    </aside>
  );
}
