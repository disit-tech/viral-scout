"use client";

import { useEffect, useState } from "react";
import { fixHref, loadSetup, missingFor, type SetupItem } from "@/lib/setup-client";

/** What a button still needs (local dashboard only): [] when ready or unknown. */
export function useNeeds(profile: string, ids: string[], local = true): SetupItem[] {
  const [missing, setMissing] = useState<SetupItem[]>([]);
  const key = ids.join(",");
  useEffect(() => {
    if (local) loadSetup(profile).then((d) => setMissing(missingFor(d, profile, key.split(",").filter(Boolean))));
  }, [profile, key, local]);
  return missing;
}

/** "Needs first: X · Y" under a disabled button, each linked to where it's fixed (install commands: hover for it). */
export function NeedsFirst({ missing, profile }: { missing: SetupItem[]; profile: string }) {
  if (!missing.length) return null;
  return (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-viral">
      Needs first:
      {missing.map((m) => {
        const href = fixHref(m.fix, profile);
        const cmd = m.fix?.kind === "command" ? m.fix.text : "";
        return href ? <a key={m.id} href={href} className="underline hover:text-text">{m.label}</a>
          : <span key={m.id} title={cmd ? `Install: ${cmd}` : undefined} className={cmd ? "cursor-help underline decoration-dotted" : ""}>{m.label}{cmd ? <code className="ml-1 rounded bg-panel-2 px-1 text-text">{cmd}</code> : null}</span>;
      })}
    </span>
  );
}
