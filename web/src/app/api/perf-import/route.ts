import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse, type NextRequest } from "next/server";
import { REPO, localOnly, runCli } from "@/lib/cli";

export const dynamic = "force-dynamic";

const SOURCES = ["meta", "tiktok", "youtube", "generic"];

/** Local only. POST multipart {profile, source, file}: saves the CSV under data/perf/imports/ and runs
 *  `perf import <profile> <file> --source <source>` (the same as the terminal), then answers with its output. */
export async function POST(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const form = await req.formData().catch(() => null);
  const profile = String(form?.get("profile") ?? ""), source = String(form?.get("source") ?? "");
  const file = form?.get("file");
  if (!/^[\w.-]+$/.test(profile) || !SOURCES.includes(source) || !(file instanceof File))
    return NextResponse.json({ ok: false, output: "profile, source and a .csv file are needed" }, { status: 400 });
  if (file.size > 20 * 1024 * 1024) return NextResponse.json({ ok: false, output: "file over 20 MB" }, { status: 400 });
  const dir = path.join(REPO, "data", "perf", "imports");
  await mkdir(dir, { recursive: true });
  const dest = path.join(dir, `${profile}-${source}-${Date.now()}.csv`);
  await writeFile(dest, Buffer.from(await file.arrayBuffer()));
  const r = await runCli(["perf", "import", profile, dest, "--source", source], undefined, 300_000);
  return NextResponse.json({ ok: r.code === 0, output: r.output.slice(-3000) });
}
