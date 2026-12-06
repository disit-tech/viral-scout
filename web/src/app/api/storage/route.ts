import { NextResponse, type NextRequest } from "next/server";
import { localOnly, runCli } from "@/lib/cli";

export const dynamic = "force-dynamic";

const FIELDS = ["stats_dir", "backup_dir", "backup_turso", "backup_after_run", "keep"];

async function status() {
  const r = await runCli(["storage", "json"], undefined, 60_000);
  const line = r.output.split("\n").filter((l) => l.startsWith("{")).pop();
  return line ? NextResponse.json(JSON.parse(line)) : NextResponse.json({ error: r.output.slice(-300) }, { status: 500 });
}

/** Local only. GET → storage settings, where each business's data and reports live (python -m viral_scout storage json). */
export async function GET(req: NextRequest) {
  return localOnly(req) ?? status();
}

/** Local only. POST {action: "set", field, value} | {action: "pull-stats"} | {action: "backup"}. */
export async function POST(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const b = await req.json().catch(() => null);
  let args: string[];
  if (b?.action === "set" && FIELDS.includes(b.field) && ["string", "boolean", "number"].includes(typeof b.value)) {
    const v = String(b.value);
    if (v.includes("\n") || v.length > 500) return NextResponse.json({ error: "bad value" }, { status: 400 });
    args = ["storage", "set", b.field, v];
  } else if (b?.action === "pull-stats" || b?.action === "backup") {
    args = ["storage", b.action];
  } else {
    return NextResponse.json({ error: "bad request" }, { status: 400 });
  }
  const r = await runCli(args, undefined, 300_000);
  if (r.code) return NextResponse.json({ error: r.output.replace(/^ERROR:\s*/m, "").trim().slice(-400) }, { status: 400 });
  const s = await status();
  const state = await s.json();
  return NextResponse.json({ ...state, message: b.action === "set" ? "Saved" : r.output.trim().split("\n").pop() });
}
