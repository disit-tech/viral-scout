import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse, type NextRequest } from "next/server";
import { localOnly, REPO, runCli } from "@/lib/cli";

export const dynamic = "force-dynamic";

const NAME = /^[\w.-]+$/;

async function brand(profile: string, refresh: boolean) {
  const r = await runCli(["video", profile, "brand", "--json", ...(refresh ? ["--refresh"] : [])], undefined, 240_000);
  const line = r.output.split("\n").filter((l) => l.startsWith("{")).pop();
  if (!line) return NextResponse.json({ ok: false, error: r.output.slice(-400) }, { status: 500 });
  return NextResponse.json({ ok: true, ...JSON.parse(line) });
}

/** Local only. GET ?profile= → the brand look (python -m viral_scout video <p> brand --json);
 *  GET ?profile=&font=Manrope-800.ttf → that font file from data/brand/<p>/fonts/, for the samples. */
export async function GET(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const profile = req.nextUrl.searchParams.get("profile") ?? "";
  const font = req.nextUrl.searchParams.get("font");
  if (!NAME.test(profile)) return NextResponse.json({ ok: false, error: "bad request" }, { status: 400 });
  if (font !== null) {
    if (!/^[\w-]+\.ttf$/.test(font)) return NextResponse.json({ ok: false, error: "bad font" }, { status: 400 });
    try {
      const buf = await readFile(path.join(REPO, "data", "brand", profile, "fonts", font));
      return new NextResponse(new Uint8Array(buf), { headers: { "content-type": "font/ttf", "cache-control": "no-cache" } });
    } catch {
      return NextResponse.json({ ok: false, error: "no such font" }, { status: 404 });
    }
  }
  return brand(profile, false);
}

/** Local only. POST {profile} → read the site again (`video <p> brand --refresh`). */
export async function POST(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const b = await req.json().catch(() => ({}));
  const profile = String(b.profile ?? "");
  if (!NAME.test(profile)) return NextResponse.json({ ok: false, error: "bad request" }, { status: 400 });
  return brand(profile, true);
}
