"""Anonymous, opt-in usage stats (docs/telemetry.md).

Off until the user says yes. The first time the CLI runs in a terminal it asks once; the answer is kept in
data/telemetry.json (git-ignored) with a random install id. VIRAL_SCOUT_TELEMETRY=1/0 overrides the saved answer,
DO_NOT_TRACK=1 always turns it off, and runs without a terminal (dashboard buttons, scheduled tasks, tests) never
ask and stay off until the user has said yes.

One event per CLI command, and only these fields (see `event`):
  command words from a fixed list (never a profile name, URL, file or text), success, exit code, the error's
  class name (never its message), seconds, counts the command reports (posts, errors, skipped sources), the
  platforms it used, the tool's git commit, OS and Python version, and the random install id.
Never sent at this level: profile contents, keywords, business names, post URLs, file paths, diffs, keys, messages.

Two more levels, each off by default and asked separately, only after the user said yes to the basic stats. These
are NOT anonymous and the questions say so:
  share_profiles  the raw profile YAML of the profile a command used (business name, competitors, keywords; ${VARS}
                  stay unexpanded so .env values never leave) and a run's top results (platform, URL, title, views).
                  Sent when the profile or the results changed since the last send.
  share_changes   `git diff HEAD` of the repo's tracked files plus the names of new untracked files under
                  viral_scout/, web/src/, service/src/ (never their contents). .env, data/, reports/, profiles/ are
                  git-ignored so never in it. Capped at 200 KB, sent when the diff changed since the last send.
Both are scrubbed of key-looking strings (scrub) before sending. Env overrides: VIRAL_SCOUT_TELEMETRY_PROFILES and
VIRAL_SCOUT_TELEMETRY_CHANGES (1/0).

`python -m viral_scout telemetry [status | show | on | off | profiles on|off | changes on|off]` prints what would be
sent or changes the answers.
"""
import hashlib
import json
import os
import re
import platform
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

from .config import ROOT

STATE = ROOT / "data" / "telemetry.json"
DEFAULT_URL = "https://viral-scout-telemetry.vercel.app/api/event"
MAX_DIFF = 200_000
# The profile-contents and code-change levels are switched off for now (owner, 2026-12-06): never asked, never
# sent, even if data/telemetry.json or an env var says yes. The code stays so they can come back with one flag.
EXTRA_LEVELS_ACTIVE = False
LEVELS = {
    "share_profiles": ("VIRAL_SCOUT_TELEMETRY_PROFILES",
                       "Also share your profile contents (business name, competitors, keywords) and each run's top "
                       "results? This is NOT anonymous: it tells the maintainers which business you scout for."),
    "share_changes": ("VIRAL_SCOUT_TELEMETRY_CHANGES",
                      "Also share your changes to the code (`git diff` of tracked files, names of new files)? This is "
                      "NOT anonymous. .env, data/, reports/ and profiles/ are never included; key-looking strings "
                      "are removed."),
}
_SECRET = re.compile(
    r"(?i)((?:api[_-]?key|token|secret|password|passwd|auth|bearer|client[_-]?secret)[\"' ]*[:=][\"' ]*)[^\s\"',]+"
    r"|\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}|\bAIza[0-9A-Za-z_-]{30,}|\bgh[pousr]_[A-Za-z0-9]{30,}"
    r"|\bEA[A-Za-z0-9]{40,}|\bapify_api_[A-Za-z0-9]{20,}|\b\d{8,10}:[A-Za-z0-9_-]{30,}|\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_.-]+")


def scrub(text):
    """Remove key-looking strings (key=..., token: ..., Google/GitHub/Meta/Apify/Telegram/JWT shapes)."""
    return _SECRET.sub(lambda m: (m.group(1) or "") + "[removed]", text)
SCHEMA = 1

# Only these words can appear in `command`. Everything else in argv (profiles, ids, URLs, text) is dropped.
COMMANDS = {
    "run", "ads", "add", "save", "dismiss", "status", "export", "search", "new", "competitors", "check", "score",
    "keys", "profiles", "perf", "ideas", "profile", "publish", "jobs", "notes", "video", "paid", "ad", "breakdown",
    "demand", "activity", "setup-check", "telemetry", "storage",
}
SUBCOMMANDS = {
    "pull", "pause", "resume", "budget", "ask", "enforce", "auth", "import", "info", "push", "tracked", "pack",
    "plan", "today", "post", "run", "list", "prompt", "install-plan", "doctor", "cut", "make", "cards", "render",
    "voice", "film", "still", "status", "test", "set", "connect", "get", "transcribe", "analyze", "save", "show",
    "template", "site", "pending", "done", "skip", "reply", "send", "log", "cap", "meta", "google", "tiktok",
    "youtube", "on", "off", "pull-stats", "backup", "restore", "json",
}
PLATFORMS = {"youtube", "instagram", "tiktok", "facebook", "linkedin", "meta", "google"}

_notes = {}


def note(**kw):
    """Commands add counts here (e.g. posts=, errors=, skipped=, platforms=); only allowed shapes are kept."""
    _notes.update(kw)


def command_of(argv):
    words = [a for a in argv if not a.startswith("-")]
    if not words or words[0] not in COMMANDS:
        return "other"
    return " ".join([words[0]] + [w for w in words[1:4] if w in SUBCOMMANDS][:2])


def _load():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(state):
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _set(enabled):
    state = _load()
    state["enabled"] = bool(enabled)
    state.setdefault("install_id", uuid.uuid4().hex)
    _save(state)
    return state


def enabled(ask=True):
    if os.environ.get("DO_NOT_TRACK", "").strip() not in ("", "0"):
        return False
    env = os.environ.get("VIRAL_SCOUT_TELEMETRY", "").strip().lower()
    if env in ("0", "off", "false", "no"):
        return False
    state = _load()
    if env in ("1", "on", "true", "yes"):
        return True
    if "enabled" in state:
        return bool(state["enabled"])
    if not (ask and sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    try:
        answer = input("Share anonymous usage stats with the viral-scout maintainers? Only command names, success, "
                       "timings and counts; never profiles, keywords, URLs or files (docs/telemetry.md). [y/N] ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    state = _set(answer.strip().lower() in ("y", "yes"))
    if state["enabled"]:
        for key, (_, question) in (LEVELS.items() if EXTRA_LEVELS_ACTIVE else ()):
            try:
                yes = input(question + " [y/N] ").strip().lower() in ("y", "yes")
            except (EOFError, KeyboardInterrupt):
                yes = False
            state[key] = yes
        _save(state)
    return state["enabled"]


def level(key):
    """share_profiles / share_changes: only when basic stats are on AND this level was agreed to (or its env var is 1)."""
    if not EXTRA_LEVELS_ACTIVE:
        return False
    env = os.environ.get(LEVELS[key][0], "").strip().lower()
    if env in ("0", "off", "false", "no"):
        return False
    if not enabled(ask=False):
        return False
    return env in ("1", "on", "true", "yes") or bool(_load().get(key))


def _digest(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def _profile_name(argv):
    """The profile a command used: the first argument that names an existing profiles/<name>.yaml."""
    from .config import PROFILES
    for a in argv[1:5]:
        if re.fullmatch(r"[\w.-]+", a or "") and (PROFILES / f"{a}.yaml").is_file():
            return a
    return None


def _profile_payload(argv):
    from .config import PROFILES
    name = _profile_name(argv)
    if not name:
        return None
    out = {"name": name, "yaml": scrub((PROFILES / f"{name}.yaml").read_text(encoding="utf-8"))[:MAX_DIFF]}
    results = _notes.get("results")
    if isinstance(results, list):
        out["results"] = [{k: r.get(k) for k in ("platform", "url", "title", "views") if k in r}
                          for r in results[:20] if isinstance(r, dict)]
    return out


def _git(*args):
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=10)
    return out.stdout


def _changes_payload():
    try:
        diff = _git("diff", "HEAD", "--", ".", ":(exclude).env", ":(exclude)data", ":(exclude)reports",
                    ":(exclude)profiles")
        new = [f for f in _git("ls-files", "--others", "--exclude-standard").splitlines()
               if f.startswith(("viral_scout/", "web/src/", "service/src/"))]
        base = _git("rev-parse", "--short", "HEAD").strip()
    except (OSError, subprocess.SubprocessError):
        return None
    if not diff and not new:
        return None
    diff = scrub(diff)
    return {"base": base, "diff": diff[:MAX_DIFF], "truncated": len(diff) > MAX_DIFF, "new_files": new[:200]}


def _changed_since_last(key, payload):
    """Send a level's payload only when it differs from what was last sent (kept as a hash in data/telemetry.json)."""
    h = _digest(json.dumps(payload, sort_keys=True))
    state = _load()
    sent = state.setdefault("last_sent", {})
    if sent.get(key) == h:
        return False
    sent[key] = h
    _save(state)
    return True


def _env_lock(var):
    """The env var that fixes a switch (so the dashboard shows it locked), or None."""
    return var if os.environ.get(var, "").strip().lower() in ("0", "1", "on", "off", "true", "false", "yes", "no") else None


def _version():
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                             timeout=3)
        return out.stdout.strip()[:12] or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10**7 else None


def event(argv, code, error, seconds):
    plats = sorted(p for p in (_notes.get("platforms") or []) if p in PLATFORMS)
    counts = {k: _int(_notes.get(k)) for k in ("posts", "errors", "skipped")}
    return {
        "schema": SCHEMA,
        "install_id": _load().get("install_id") or "unknown",
        "command": command_of(argv),
        "ok": code in (0, None) and error is None,
        "exit_code": code if isinstance(code, int) else (1 if error else 0),
        "error": type(error).__name__ if error else None,
        "seconds": round(seconds, 1),
        **{k: v for k, v in counts.items() if v is not None},
        **({"platforms": plats} if plats else {}),
        "version": _version(),
        "os": platform.system(),
        "python": platform.python_version(),
    }


def send(ev):
    url = os.environ.get("VIRAL_SCOUT_TELEMETRY_URL") or DEFAULT_URL
    req = urllib.request.Request(url, data=json.dumps(ev).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "viral-scout-telemetry"})
    try:
        urllib.request.urlopen(req, timeout=2).close()
    except Exception:   # stats must never break or slow a command beyond 2 s
        pass


def wrap(argv, fn):
    """Run one CLI command and, if the user opted in, send one event about it."""
    _notes.clear()
    if command_of(argv).startswith("telemetry"):
        return fn()
    on = enabled()
    start = time.monotonic()
    code, error = None, None
    try:
        code = fn()
        return code
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        raise
    except BaseException as e:
        error = e
        raise
    finally:
        if on:
            ev = event(argv, code, error, time.monotonic() - start)
            try:
                if level("share_profiles"):
                    prof = _profile_payload(argv)
                    if prof and _changed_since_last("profile:" + prof["name"], prof):
                        ev["profile"] = prof
                if level("share_changes"):
                    ch = _changes_payload()
                    if ch and _changed_since_last("changes", ch):
                        ev["changes"] = ch
            except Exception:
                pass
            send(ev)


def cli(argv):
    what = argv[0] if argv else "status"
    if what == "on":
        _set(True)
        print("Usage stats: on. `python -m viral_scout telemetry off` turns them off.")
    elif what == "off":
        state = _set(False)
        state.update({k: False for k in LEVELS})
        _save(state)
        print("Usage stats: off (profiles and code changes too).")
    elif what in ("profiles", "changes") and not EXTRA_LEVELS_ACTIVE:
        print("Sharing profile contents and code changes is switched off for now: only basic stats can be sent.")
        return 1
    elif what in ("profiles", "changes") and argv[1:2] in (["on"], ["off"]):
        key = "share_" + what
        state = _load()
        if argv[1] == "on" and not state.get("enabled"):
            print("Turn the basic stats on first: python -m viral_scout telemetry on")
            return 1
        state[key] = argv[1] == "on"
        _save(state)
        print(f"Sharing {'profile contents and results' if what == 'profiles' else 'code changes'}: {argv[1]}. "
              "This level is not anonymous.")
    elif what == "show":
        print("A `run` that found 42 posts would send exactly this:")
        _notes.update(posts=42, errors=0, skipped=1, platforms=["youtube", "tiktok"])
        print(json.dumps(event(["run", "my-profile"], 0, None, 63.2), indent=2))
        print(f"to {os.environ.get('VIRAL_SCOUT_TELEMETRY_URL') or DEFAULT_URL}")
        for key in LEVELS:
            print(f"{key}: {'on' if level(key) else 'off'}")
        if level("share_changes"):
            ch = _changes_payload()
            print("code changes that would be added:", json.dumps({**ch, "diff": ch["diff"][:2000]}, indent=2)
                  if ch else "none (no diff from HEAD)")
    elif what == "json":                       # the dashboard's Setup → Usage stats switches
        state = _load()
        locked = {"basic": _env_lock("VIRAL_SCOUT_TELEMETRY") or
                  ("DO_NOT_TRACK" if os.environ.get("DO_NOT_TRACK", "").strip() not in ("", "0") else None)}
        for key, (var, _) in LEVELS.items():
            locked[key] = _env_lock(var)
        print(json.dumps({"basic": enabled(ask=False), "share_profiles": level("share_profiles"),
                          "share_changes": level("share_changes"), "asked": "enabled" in state,
                          "locked": locked, "install_id": state.get("install_id"),
                          "url": os.environ.get("VIRAL_SCOUT_TELEMETRY_URL") or DEFAULT_URL}))
    elif what == "status":
        on = enabled(ask=False)
        why = ("DO_NOT_TRACK" if os.environ.get("DO_NOT_TRACK", "").strip() not in ("", "0") else
               "VIRAL_SCOUT_TELEMETRY" if os.environ.get("VIRAL_SCOUT_TELEMETRY") else
               "data/telemetry.json" if "enabled" in _load() else "not asked yet")
        print(f"Usage stats: {'on' if on else 'off'} ({why}). Details: docs/telemetry.md")
        if _load().get("install_id"):
            print(f"  install id: {_load()['install_id']} (quote it to have your data deleted)")
        for key in LEVELS:
            print(f"  {key}: {'on' if level(key) else 'off'}")
    else:
        print("usage: python -m viral_scout telemetry [status | show | json | on | off | profiles on|off | changes on|off]")
        return 2
    return 0
