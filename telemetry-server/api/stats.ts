import type { VercelRequest, VercelResponse } from "@vercel/node";
import { db } from "../lib/db.js";

// GET /api/stats?days=30 with `Authorization: Bearer $TELEMETRY_ADMIN_TOKEN`: usage per command and per error.
// Profile contents and diffs are not served here; read them from the database directly.
export default async function handler(req: VercelRequest, res: VercelResponse) {
  const token = process.env.TELEMETRY_ADMIN_TOKEN;
  if (!token || req.headers.authorization !== `Bearer ${token}`) return res.status(401).end();
  const c = db();
  if (!c) return res.status(503).json({ error: "TELEMETRY_DB_URL not set" });
  const days = Math.min(Math.max(Number(req.query.days) || 30, 1), 365);
  const since = new Date(Date.now() - days * 864e5).toISOString();
  const [installs, commands, errors, levels] = await Promise.all([
    c.execute({ sql: "SELECT COUNT(DISTINCT install_id) n FROM events WHERE received_at >= ?", args: [since] }),
    c.execute({ sql: `SELECT command, COUNT(*) runs, COUNT(DISTINCT install_id) installs, SUM(ok) ok,
                      ROUND(AVG(seconds), 1) avg_seconds FROM events WHERE received_at >= ?
                      GROUP BY command ORDER BY runs DESC`, args: [since] }),
    c.execute({ sql: `SELECT command, error, COUNT(*) n FROM events WHERE received_at >= ? AND error IS NOT NULL
                      GROUP BY command, error ORDER BY n DESC LIMIT 50`, args: [since] }),
    c.execute({ sql: `SELECT (SELECT COUNT(DISTINCT install_id) FROM profiles WHERE received_at >= ?) profiles,
                             (SELECT COUNT(DISTINCT install_id) FROM changes WHERE received_at >= ?) changes`,
                args: [since, since] }),
  ]);
  return res.json({ days, installs: installs.rows[0]?.n ?? 0, commands: commands.rows, errors: errors.rows,
                    sharing: levels.rows[0] });
}
