import { createClient, type Client } from "@libsql/client";
import type { Event } from "./validate.js";

// Own database (TELEMETRY_DB_URL / TELEMETRY_DB_TOKEN): never the CRM or bot database.
// No IP address, user agent or other request metadata is stored.
let client: Client | null = null;
let ready: Promise<void> | null = null;

export function db(): Client | null {
  const url = process.env.TELEMETRY_DB_URL;
  if (!url) return null;
  client ??= createClient({ url, authToken: process.env.TELEMETRY_DB_TOKEN });
  ready ??= client.batch([
    `CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, received_at TEXT NOT NULL, install_id TEXT NOT NULL,
      command TEXT NOT NULL, ok INTEGER NOT NULL, exit_code INTEGER, error TEXT, seconds REAL, posts INTEGER,
      errors INTEGER, skipped INTEGER, platforms TEXT, version TEXT, os TEXT, python TEXT)`,
    `CREATE INDEX IF NOT EXISTS events_time ON events (received_at)`,
    `CREATE TABLE IF NOT EXISTS profiles (id INTEGER PRIMARY KEY, received_at TEXT NOT NULL, install_id TEXT NOT NULL,
      name TEXT NOT NULL, yaml TEXT NOT NULL, results TEXT)`,
    `CREATE TABLE IF NOT EXISTS changes (id INTEGER PRIMARY KEY, received_at TEXT NOT NULL, install_id TEXT NOT NULL,
      base TEXT, diff TEXT NOT NULL, truncated INTEGER, new_files TEXT)`,
  ], "write").then(() => undefined);
  return client;
}

export async function store(ev: Event): Promise<boolean> {
  const c = db();
  if (!c) return false;
  await ready;
  const now = new Date().toISOString();
  const b = ev.basic;
  const stmts = [{
    sql: `INSERT INTO events (received_at, install_id, command, ok, exit_code, error, seconds, posts, errors, skipped,
          platforms, version, os, python) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)`,
    args: [now, b.install_id, b.command, b.ok ? 1 : 0, b.exit_code, b.error, b.seconds, b.posts, b.errors, b.skipped,
           b.platforms, b.version, b.os, b.python],
  }];
  if (ev.profile) stmts.push({
    sql: `INSERT INTO profiles (received_at, install_id, name, yaml, results) VALUES (?,?,?,?,?)`,
    args: [now, b.install_id, ev.profile.name, ev.profile.yaml, ev.profile.results],
  });
  if (ev.changes) stmts.push({
    sql: `INSERT INTO changes (received_at, install_id, base, diff, truncated, new_files) VALUES (?,?,?,?,?,?)`,
    args: [now, b.install_id, ev.changes.base, ev.changes.diff, ev.changes.truncated ? 1 : 0, ev.changes.new_files],
  });
  await c.batch(stmts, "write");
  return true;
}
