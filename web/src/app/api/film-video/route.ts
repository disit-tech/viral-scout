import fs from "node:fs";
import path from "node:path";
import { Readable } from "node:stream";
import { type NextRequest } from "next/server";
import { REPO, localOnly } from "@/lib/cli";

export const dynamic = "force-dynamic";

const NAME = /^[\w.-]{1,120}$/;

/** Local only. GET ?profile=&film=&file= → a film's finished mp4 from data/video/<profile>/films/<film>/out/, with
 *  Range support so the Activity page's player can seek. Names are checked and the path must stay inside out/. */
export async function GET(req: NextRequest) {
  const deny = localOnly(req);
  if (deny) return deny;
  const q = req.nextUrl.searchParams;
  const profile = q.get("profile") ?? "", film = q.get("film") ?? "", file = q.get("file") ?? "";
  if (![profile, film, file].every((v) => NAME.test(v) && !v.includes("..")) || !file.endsWith(".mp4")) {
    return new Response("bad name", { status: 400 });
  }
  const dir = path.join(REPO, "data", "video", profile, "films", film, "out");
  const full = path.join(dir, file);
  if (path.dirname(full) !== dir) return new Response("bad path", { status: 400 });
  let size: number;
  try {
    size = fs.statSync(full).size;
  } catch {
    return new Response("not found", { status: 404 });
  }
  const range = /bytes=(\d*)-(\d*)/.exec(req.headers.get("range") ?? "");
  if (range) {
    const start = range[1] ? Number(range[1]) : Math.max(0, size - Number(range[2]));
    const end = range[1] && range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
    if (start >= size || start > end) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${size}` } });
    const body = Readable.toWeb(fs.createReadStream(full, { start, end })) as ReadableStream;
    return new Response(body, {
      status: 206,
      headers: { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Content-Length": String(end - start + 1), "Content-Range": `bytes ${start}-${end}/${size}` },
    });
  }
  const body = Readable.toWeb(fs.createReadStream(full)) as ReadableStream;
  return new Response(body, { headers: { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Content-Length": String(size) } });
}
