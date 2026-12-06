"""Where data lives, and the copies that make it easy to read and hard to lose (docs/storage.md).

Two stores, one settings file (data/storage.json, git-ignored):

1. Usage stats (maintainers). The telemetry server writes them to its Turso DB (TELEMETRY_DB_URL/TOKEN).
   `pull_stats` copies them into Markdown so Claude and Obsidian can read them:
     <stats_dir>/summary.md                        last 30 days: installs, runs per command, errors, sharing
     <stats_dir>/events/YYYY-MM.md                 every event of the month
     <stats_dir>/profiles/<install>-<profile>.md   latest shared profile YAML + top results
     <stats_dir>/changes/<install>/<date>-<id>.md  each shared diff
   Default stats_dir: ${OBSIDIAN_VAULT}/shared/viral-scout-usage, else reports/usage.

2. Business data. The working store stays local: data/<profile>.sqlite (snapshots for growth math) and the JSON in
   data/. Markdown reports already go to each profile's output_dir (usually the Obsidian vault). `backup` copies the
   SQLite files (a consistent snapshot) and data/*.json to:
     - a folder (backup_dir/<YYYY-MM-DD_HHMMSS>/), keeping the newest `keep` copies, and/or
     - a Turso DB (BACKUP_DB_URL/TOKEN): table `files`, one zlib-compressed row per file version, written only
       when the file changed, newest `keep` versions per file.
   `restore` writes a backed-up file to data/restored/ (never over the live file).

CLI: python -m viral_scout storage [json | set <field> <value> | pull-stats | backup | restore <file> [--from turso|folder]]
"""
import base64
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import ROOT

DATA = ROOT / "data"
SETTINGS = DATA / "storage.json"
DEFAULTS = {"stats_dir": "", "backup_dir": "", "backup_turso": False, "backup_after_run": False, "keep": 10}
FIELDS = {"stats_dir": str, "backup_dir": str, "backup_turso": bool, "backup_after_run": bool, "keep": int}


# ---------- settings ----------

def settings():
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS or k.startswith("last_")}}


def _save(s):
    DATA.mkdir(exist_ok=True)
    SETTINGS.write_text(json.dumps(s, indent=2), encoding="utf-8")


def set_field(field, value):
    if field not in FIELDS:
        raise ValueError(f"unknown setting {field} (one of {', '.join(FIELDS)})")
    kind = FIELDS[field]
    if kind is bool:
        value = str(value).strip().lower() in ("1", "true", "on", "yes")
    elif kind is int:
        value = int(value)
        if not 1 <= value <= 1000:
            raise ValueError("keep must be 1-1000")
    else:
        value = str(value).strip()
        if "\n" in value:
            raise ValueError("one line only")
    s = settings()
    s[field] = value
    _save(s)
    return s


def stats_dir():
    s = settings()["stats_dir"]
    if s:
        return Path(os.path.expandvars(s))
    vault = os.environ.get("OBSIDIAN_VAULT")
    return Path(vault) / "shared" / "viral-scout-usage" if vault else ROOT / "reports" / "usage"


def _stamp(key):
    s = settings()
    s[f"last_{key}"] = datetime.now().isoformat(timespec="seconds")
    _save(s)


# ---------- libSQL over HTTP (Turso), no extra dependency ----------

def _db(prefix):
    url, token = os.environ.get(f"{prefix}_DB_URL", "").strip(), os.environ.get(f"{prefix}_DB_TOKEN", "").strip()
    if not url:
        return None
    return url.replace("libsql://", "https://", 1).rstrip("/") + "/v2/pipeline", token


def _arg(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, bool):
        return {"type": "integer", "value": str(int(v))}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    if isinstance(v, float):
        return {"type": "float", "value": v}
    if isinstance(v, bytes):
        return {"type": "blob", "base64": base64.b64encode(v).decode()}
    return {"type": "text", "value": str(v)}


def _val(c):
    t = c.get("type")
    if t == "null":
        return None
    if t == "integer":
        return int(c["value"])
    if t == "blob":
        return base64.b64decode(c.get("base64") or "")
    return c.get("value")


def query(conn, statements):
    """Run [(sql, args), ...] in one pipeline; returns a list of row lists (dicts by column name)."""
    url, token = conn
    reqs = [{"type": "execute", "stmt": {"sql": sql, "args": [_arg(a) for a in args]}} for sql, args in statements]
    body = json.dumps({"requests": reqs + [{"type": "close"}]}).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        results = json.load(r)["results"]
    out = []
    for res in results[:len(statements)]:
        if res.get("type") == "error":
            raise RuntimeError(res["error"].get("message", "query failed"))
        rs = res["response"]["result"]
        cols = [c["name"] for c in rs["cols"]]
        out.append([dict(zip(cols, map(_val, row))) for row in rs["rows"]])
    return out


# ---------- 1. usage stats → Markdown ----------

def _md_table(rows, cols):
    if not rows:
        return "_none_\n"
    esc = lambda v: "" if v is None else str(v).replace("|", "\\|").replace("\n", " ")
    return ("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n" +
            "".join("| " + " | ".join(esc(r.get(c)) for c in cols) + " |\n" for r in rows))


def _write(path, text):
    """Write only when the content changed (keeps Obsidian and git-style sync quiet)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8")
    return True


def render_stats(events, profiles, changes, now=None):
    """{relative path: markdown} for the pulled rows. Pure, so it's testable without a DB."""
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(days=30)).isoformat()
    recent = [e for e in events if e["received_at"] >= since]
    by_cmd = {}
    for e in recent:
        c = by_cmd.setdefault(e["command"], {"command": e["command"], "runs": 0, "ok": 0, "installs": set(), "secs": 0.0})
        c["runs"] += 1
        c["ok"] += 1 if e["ok"] else 0
        c["installs"].add(e["install_id"])
        c["secs"] += e.get("seconds") or 0
    cmd_rows = [{"command": c["command"], "runs": c["runs"], "installs": len(c["installs"]),
                 "success": f"{round(100 * c['ok'] / c['runs'])}%", "avg seconds": round(c["secs"] / c["runs"], 1)}
                for c in sorted(by_cmd.values(), key=lambda c: -c["runs"])]
    errs = {}
    for e in recent:
        if e.get("error"):
            k = (e["command"], e["error"])
            errs[k] = errs.get(k, 0) + 1
    err_rows = [{"command": k[0], "error": k[1], "count": n} for k, n in sorted(errs.items(), key=lambda x: -x[1])]
    os_rows = {}
    for e in recent:
        os_rows[e.get("os") or "?"] = os_rows.get(e.get("os") or "?", 0) + 1
    files = {}
    files["summary.md"] = (
        f"---\ntype: usage-stats\nupdated: {now.date().isoformat()}\n---\n\n# viral-scout usage, last 30 days\n\n"
        f"Pulled from the telemetry DB by `python -m viral_scout storage pull-stats`. Opt-in only (docs/telemetry.md).\n\n"
        f"- Installs: **{len({e['install_id'] for e in recent})}**, runs: **{len(recent)}**\n"
        f"- Sharing profiles: {len({p['install_id'] for p in profiles})} installs, "
        f"sharing code changes: {len({c['install_id'] for c in changes})} installs (all time)\n\n"
        f"## Runs per command\n\n{_md_table(cmd_rows, ['command', 'runs', 'installs', 'success', 'avg seconds'])}\n"
        f"## Errors\n\n{_md_table(err_rows, ['command', 'error', 'count'])}\n"
        f"## OS\n\n{_md_table([{'os': k, 'runs': v} for k, v in os_rows.items()], ['os', 'runs'])}")
    months = {}
    for e in events:
        months.setdefault(e["received_at"][:7], []).append(e)
    for m, rows in months.items():
        for r in rows:
            r["install"] = r["install_id"][:8]
            r["time"] = r["received_at"][:16].replace("T", " ")
            r["result"] = "ok" if r["ok"] else (r.get("error") or f"exit {r.get('exit_code')}")
        files[f"events/{m}.md"] = (f"# Usage events {m}\n\n" + _md_table(
            rows, ["time", "install", "command", "result", "seconds", "posts", "platforms", "version", "os"]))
    latest = {}
    for p in profiles:
        latest[(p["install_id"], p["name"])] = p            # rows come oldest first
    for (inst, name), p in latest.items():
        try:
            results = json.loads(p.get("results") or "[]")
        except ValueError:
            results = []
        files[f"profiles/{inst[:8]}-{name}.md"] = (
            f"---\ntype: shared-profile\ninstall: {inst}\nprofile: {name}\nreceived: {p['received_at']}\n---\n\n"
            f"# {name}\n\nShared by install `{inst[:8]}` on {p['received_at'][:10]} (opt-in, not anonymous).\n\n"
            f"## Profile\n\n```yaml\n{p['yaml'].rstrip()}\n```\n\n## Top results\n\n"
            f"{_md_table(results, ['platform', 'views', 'title', 'url'])}")
    for c in changes:
        try:
            new = json.loads(c.get("new_files") or "[]")
        except ValueError:
            new = []
        files[f"changes/{c['install_id'][:8]}/{c['received_at'][:10]}-{c['id']}.md"] = (
            f"---\ntype: shared-changes\ninstall: {c['install_id']}\nbase: {c.get('base')}\nreceived: {c['received_at']}\n---\n\n"
            f"# Code changes from `{c['install_id'][:8]}` on {c['received_at'][:10]}\n\nBased on commit `{c.get('base')}`"
            f"{' (diff truncated at 200 KB)' if c.get('truncated') else ''}.\n\n"
            + (f"New files: {', '.join(f'`{f}`' for f in new)}\n\n" if new else "")
            + f"```diff\n{(c.get('diff') or '').rstrip()}\n```\n")
    return files


def pull_stats(quiet=False):
    conn = _db("TELEMETRY")
    if not conn:
        raise RuntimeError("TELEMETRY_DB_URL is not set (Setup → General, or .env)")
    events, profiles, changes = query(conn, [
        ("SELECT * FROM events ORDER BY id", []),
        ("SELECT * FROM profiles ORDER BY id", []),
        ("SELECT * FROM changes ORDER BY id", []),
    ])
    out = stats_dir()
    files = render_stats(events, profiles, changes)
    written = sum(_write(out / rel, text) for rel, text in files.items())
    _stamp("pull_stats")
    if not quiet:
        print(f"usage stats: {len(events)} events, {len(profiles)} profiles, {len(changes)} diffs → {out} "
              f"({written} files updated)")
    return {"dir": str(out), "events": len(events), "profiles": len(profiles), "changes": len(changes),
            "written": written}


# ---------- 2. business data backup ----------

def backup_files():
    """(name, bytes) for every file to back up: a consistent copy of each SQLite DB, and data/*.json."""
    out = []
    for f in sorted(DATA.glob("*.sqlite")):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / f.name
            src = sqlite3.connect(f)
            snap = sqlite3.connect(dst)
            try:
                src.backup(snap)
            finally:
                snap.close()
                src.close()
            out.append((f.name, dst.read_bytes()))
    for f in sorted(DATA.glob("*.json")):
        if f.name not in ("storage.json", "telemetry.json"):
            out.append((f.name, f.read_bytes()))
    return out


def _backup_folder(files, dest, keep, now):
    root = Path(os.path.expandvars(dest))
    target = root / now.strftime("%Y-%m-%d_%H%M%S")
    target.mkdir(parents=True, exist_ok=True)
    for name, data in files:
        (target / name).write_bytes(data)
    copies = sorted(p for p in root.iterdir() if p.is_dir() and len(p.name) == 17 and p.name[4] == "-")
    for old in copies[:-keep]:
        shutil.rmtree(old, ignore_errors=True)
    return str(target)


def _backup_turso(files, keep, now):
    conn = _db("BACKUP")
    if not conn:
        raise RuntimeError("BACKUP_DB_URL is not set (Setup → General, or .env)")
    query(conn, [("CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, taken_at TEXT NOT NULL, name TEXT NOT NULL, "
                  "sha256 TEXT NOT NULL, size INTEGER NOT NULL, data BLOB NOT NULL)", []),
                 ("CREATE INDEX IF NOT EXISTS files_name ON files (name, id)", [])])
    latest = {r["name"]: r["sha256"] for r in query(conn, [(
        "SELECT name, sha256 FROM files WHERE id IN (SELECT MAX(id) FROM files GROUP BY name)", [])])[0]}
    sent = 0
    for name, data in files:
        sha = hashlib.sha256(data).hexdigest()
        if latest.get(name) == sha:
            continue
        query(conn, [("INSERT INTO files (taken_at, name, sha256, size, data) VALUES (?,?,?,?,?)",
                      [now.isoformat(timespec="seconds"), name, sha, len(data), zlib.compress(data, 9)]),
                     ("DELETE FROM files WHERE name = ? AND id NOT IN (SELECT id FROM files WHERE name = ? "
                      "ORDER BY id DESC LIMIT ?)", [name, name, keep])])
        sent += 1
    return sent


def backup(quiet=False):
    s = settings()
    if not s["backup_dir"] and not s["backup_turso"]:
        raise RuntimeError("no backup target: set a backup folder or turn on the Turso backup (Setup → Storage)")
    now = datetime.now()
    files = backup_files()
    res = {"files": len(files), "bytes": sum(len(d) for _, d in files)}
    if s["backup_dir"]:
        res["folder"] = _backup_folder(files, s["backup_dir"], s["keep"], now)
    if s["backup_turso"]:
        res["turso_changed"] = _backup_turso(files, s["keep"], now)
    _stamp("backup")
    if not quiet:
        print(f"backup: {res['files']} files ({res['bytes'] // 1024} KB)"
              + (f" → {res['folder']}" if "folder" in res else "")
              + (f"; Turso: {res['turso_changed']} changed files uploaded" if "turso_changed" in res else ""))
    return res


def maybe_backup_after_run():
    """Called after a scout run; a failed backup never fails the run."""
    if not settings()["backup_after_run"]:
        return
    try:
        backup(quiet=True)
    except Exception as err:
        print(f"backup after run skipped: {err}", file=sys.stderr)


def restore(name, source="turso"):
    if "/" in name or "\\" in name or name.startswith("."):
        raise ValueError("file name only, e.g. bright-solar.sqlite")
    out = DATA / "restored" / name
    out.parent.mkdir(parents=True, exist_ok=True)
    if source == "turso":
        conn = _db("BACKUP")
        if not conn:
            raise RuntimeError("BACKUP_DB_URL is not set")
        rows = query(conn, [("SELECT data, taken_at FROM files WHERE name = ? ORDER BY id DESC LIMIT 1", [name])])[0]
        if not rows:
            raise RuntimeError(f"{name} is not in the Turso backup")
        out.write_bytes(zlib.decompress(rows[0]["data"]))
        when = rows[0]["taken_at"]
    else:
        root = Path(os.path.expandvars(settings()["backup_dir"] or ""))
        copies = sorted((p for p in root.glob(f"*/{name}")), key=lambda p: p.parent.name) if root.name else []
        if not copies:
            raise RuntimeError(f"{name} is not in the backup folder")
        shutil.copyfile(copies[-1], out)
        when = copies[-1].parent.name
    print(f"restored {name} from {source} ({when}) → {out}. Check it, then replace data/{name} yourself.")
    return str(out)


# ---------- status for the dashboard ----------

def status():
    from . import config
    s = settings()
    reports = []
    for p in sorted(config.PROFILES.glob("*.yaml")):
        if p.name.startswith("_") or p.name.startswith("example-"):
            continue
        try:
            cfg = config.load(p.stem)
            reports.append({"profile": p.stem, "reports": cfg["output_dir"], "swipe": cfg.get("swipe_dir") or "",
                            "db": cfg["db"]})
        except Exception:
            continue
    return {**s, "stats_dir_resolved": str(stats_dir()),
            "telemetry_db": bool(os.environ.get("TELEMETRY_DB_URL")), "backup_db": bool(os.environ.get("BACKUP_DB_URL")),
            "local": {"data": str(DATA), "sqlite": len(list(DATA.glob("*.sqlite"))), "json": len(list(DATA.glob("*.json")))},
            "profiles": reports}


def cli(argv):
    what = argv[0] if argv else "json"
    try:
        if what == "json":
            print(json.dumps(status()))
        elif what == "set" and len(argv) >= 2:
            set_field(argv[1], argv[2] if len(argv) > 2 else "")
            print(json.dumps(status()))
        elif what == "pull-stats":
            pull_stats()
        elif what == "backup":
            backup()
        elif what == "restore" and len(argv) >= 2:
            restore(argv[1], argv[argv.index("--from") + 1] if "--from" in argv[:-1] else "turso")
        else:
            print("usage: python -m viral_scout storage [json | set <field> <value> | pull-stats | backup | "
                  "restore <file> [--from turso|folder]]")
            return 2
    except (RuntimeError, ValueError, OSError) as err:
        print(f"ERROR: {err}")
        return 1
    return 0
