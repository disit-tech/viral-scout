import type { VercelRequest, VercelResponse } from "@vercel/node";
import { validate } from "../lib/validate.js";
import { store } from "../lib/db.js";

// POST /api/event: one opt-in event from the CLI. Returns 204 even when storage is off, so clients never retry.
export default async function handler(req: VercelRequest, res: VercelResponse) {
  if (req.method !== "POST") return res.status(405).end();
  if (Number(req.headers["content-length"] ?? 0) > 600_000) return res.status(413).end();
  const ev = validate(req.body);
  if (!ev) return res.status(400).end();
  try {
    await store(ev);
  } catch (err) {
    console.error("telemetry store failed", (err as Error).name);
  }
  return res.status(204).end();
}
