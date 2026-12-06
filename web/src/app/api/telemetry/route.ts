import { NextResponse, type NextRequest } from "next/server";
import { localOnly, runCli } from "@/lib/cli";

export const dynamic = "force-dynamic";

async function status() {
  const r = await runCli(["telemetry", "json"], undefined, 30_000);
  const line = r.output.split("\n").filter((l) => l.startsWith("{")).pop();
  return line ? NextResponse.json(JSON.parse(line)) : NextResponse.json({ error: r.output.slice(-300) }, { status: 500 });
}

/** Local only. GET → the opt-in usage stats switches (python -m viral_scout telemetry json). */
export async function GET(req: NextRequest) {
  return localOnly(req) ?? status();
}

/** Local only. POST {level: "basic" | "profiles" | "changes", on: boolean} → flips one switch, returns the new state. */
export async function POST(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const body = await req.json().catch(() => null);
  const level = body?.level;
  if (!["basic", "profiles", "changes"].includes(level) || typeof body?.on !== "boolean")
    return NextResponse.json({ error: "bad request" }, { status: 400 });
  const word = body.on ? "on" : "off";
  const r = await runCli(level === "basic" ? ["telemetry", word] : ["telemetry", level, word], undefined, 30_000);
  if (r.code) return NextResponse.json({ error: r.output.trim().slice(-300) }, { status: 400 });
  return status();
}
