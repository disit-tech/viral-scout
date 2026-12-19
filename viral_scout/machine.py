"""This PC, for the Activity page: the graphics card (temperature, load, clock, memory, with a history), the heavy
processes that are working right now (Blender, ffmpeg, voice, render scripts), film renders with their progress,
and the scheduled tasks that are running or due next.

Everything is read locally and for free: nvidia-smi, the process list, the films' work/send.log or chain.log,
scripts/tasks.ps1, and the Windows event log for crashes (blue screens, power loss).
The slow reads are cached (processes 10 s, tasks 30 s) because the page polls every 3 s.

  python -m viral_scout activity machine     # JSON of all of it

Why (owner, 2026-12-14): a kitchen film render died overnight at 97 C (the laptop GPU throttled to 210 MHz, then a
CUDA crash). The renders now wait below 80 C before each chunk; this page shows that, and everything else that runs.
"""
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config

LIVE = config.ROOT / "data" / "activity"
GPU_LOG = LIVE / "_gpu.jsonl"
GPU_EVERY = 20          # seconds between stored GPU samples
GPU_KEEP_H = 24
HOT_C = 80              # the renders wait below this before each chunk
NOWIN = 0x08000000 if os.name == "nt" else 0   # CREATE_NO_WINDOW


def _now():
    return datetime.now(timezone.utc)


def _cached(name, max_age, fn):
    path = LIVE / f"_{name}-cache.json"
    try:
        c = json.loads(path.read_text(encoding="utf-8"))
        if time.time() - c.get("at", 0) < max_age:
            return c["data"]
    except (OSError, ValueError, KeyError):
        pass
    data = fn()
    try:
        LIVE.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": time.time(), "data": data}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
    return data


def _num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# ---- graphics card -------------------------------------------------------------------------------------------------

_GPU_FIELDS = ["name", "temperature.gpu", "utilization.gpu", "clocks.gr", "clocks.max.gr", "memory.used",
               "memory.total", "power.draw"]
_THERMAL = ["clocks_event_reasons.hw_thermal_slowdown", "clocks_event_reasons.sw_thermal_slowdown"]


def _smi(fields):
    r = subprocess.run(["nvidia-smi", f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"],
                       capture_output=True, text=True, timeout=10, creationflags=NOWIN)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:200] or f"nvidia-smi exit {r.returncode}")
    return [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]


def gpu_now():
    """{name, temp_c, util_pct, clock_mhz, clock_max_mhz, mem_used_mb, mem_total_mb, power_w, thermal_slowdown}
    or {error}. NVIDIA only (nvidia-smi); other cards → {available: False}."""
    try:
        v = _smi(_GPU_FIELDS)
    except FileNotFoundError:
        return {"available": False, "error": "nvidia-smi not found (NVIDIA cards only)"}
    except Exception as err:  # noqa: BLE001 (never break the page)
        return {"available": False, "error": str(err)[:200]}
    g = {"available": True, "name": v[0], "temp_c": _num(v[1]), "util_pct": _num(v[2]), "clock_mhz": _num(v[3]),
         "clock_max_mhz": _num(v[4]), "mem_used_mb": _num(v[5]), "mem_total_mb": _num(v[6]), "power_w": _num(v[7])}
    try:
        t = _smi(_THERMAL)
        g["thermal_slowdown"] = any(x.lower() == "active" for x in t)
    except Exception:  # noqa: BLE001 (older drivers name these fields differently)
        g["thermal_slowdown"] = None
    return g


def _store_sample(g):
    """Append a sample every GPU_EVERY s (only while someone reads the page or a job asks), keep GPU_KEEP_H hours."""
    if not g.get("available"):
        return
    now = time.time()
    try:
        last = GPU_LOG.stat().st_mtime if GPU_LOG.exists() else 0
        if now - last < GPU_EVERY:
            return
        LIVE.mkdir(parents=True, exist_ok=True)
        row = {"t": _now().isoformat(timespec="seconds"), "temp": g["temp_c"], "util": g["util_pct"],
               "clock": g["clock_mhz"]}
        with open(GPU_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        if GPU_LOG.stat().st_size > 600_000:          # ~24 h at one sample per 20 s: trim the oldest
            cut = (_now() - timedelta(hours=GPU_KEEP_H)).isoformat()
            keep = [ln for ln in GPU_LOG.read_text(encoding="utf-8").splitlines() if _t(ln) >= cut]
            GPU_LOG.write_text("\n".join(keep) + "\n", encoding="utf-8")
    except OSError:
        pass


def _t(line):
    try:
        return json.loads(line).get("t", "")
    except ValueError:
        return ""


def _iso(s):
    """Task Scheduler times have 7 fraction digits ("...00.0000000-06:00"): trim to what Python reads."""
    try:
        return datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", s))
    except (TypeError, ValueError):
        return None


def gpu_history(hours=6):
    cut = (_now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    out = []
    try:
        for ln in GPU_LOG.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("t", "") >= cut:
                out.append(r)
    except OSError:
        pass
    return out


def sample():
    """One reading now (stored in the history). For a scheduled or render script that wants the chart filled while
    nobody has the page open: `python -m viral_scout activity sample`."""
    g = gpu_now()
    _store_sample(g)
    return g


# ---- heavy processes -----------------------------------------------------------------------------------------------

_PROC_NAMES = ("blender.exe", "ffmpeg.exe", "python.exe", "pythonw.exe", "pwsh.exe", "powershell.exe", "node.exe")
_SKIP = re.compile(r"tasks\.ps1 list|dashboard\.ps1|Get-CimInstance|mcp_server|mcp-for-blender|next[\\/]dist|next dev|"
                   r"viral_scout activity|-m viral_scout\.mcp|uvicorn|jupyter", re.I)


def _label(name, cmd):
    """(kind, what) for a process worth showing, or None."""
    n, c = name.lower(), cmd or ""
    if n == "blender.exe":
        if " -b" in c or "--background" in c:
            m = re.search(r"-P\s+(\S+)", c)
            fr = re.search(r"--from\s+(\d+)\s+--to\s+(\d+)", c)
            return "render", f"Blender render {m.group(1) if m else ''}" + (f", frames {fr.group(1)}-{fr.group(2)}" if fr else "")
        return "app", "Blender (open in a window)"
    if n == "ffmpeg.exe":
        out = c.strip().split()[-1].strip('"') if c.strip() else ""
        return "encode", f"ffmpeg → {Path(out).name}" if out else "ffmpeg"
    if _SKIP.search(c):
        return None
    if n in ("python.exe", "pythonw.exe"):
        m = re.search(r"-m\s+(viral_scout(?:\.[\w.]+)?)\s*(.*)", c)
        if m:
            mod, rest = m.group(1), m.group(2)
            if mod == "viral_scout.video.voice":
                film = re.search(r"films[\\/]([\w.-]+)", rest)
                return "voice", "Voice clone" + (f" for {film.group(1)}" if film else "")
            return "viral-scout", ("viral-scout " + re.sub(r"\s+", " ", rest))[:160]
        m = re.search(r"([\w.-]+\.py)\b(.*)", c)
        if m:
            return "script", f"{m.group(1)}{m.group(2)[:100]}"
        return None
    if n in ("pwsh.exe", "powershell.exe"):
        m = re.search(r"-File\s+\"?([^\"]+?\.ps1)\"?(\s|$)", c, re.I)
        if m:
            p = Path(m.group(1))
            return "script", f"{p.name} ({p.parent.name})"
        return None
    if n == "node.exe" and re.search(r"hyperframes|remotion|puppeteer", c, re.I):
        return "render", "HyperFrames render"
    return None


def _procs_raw():
    if os.name != "nt":
        r = subprocess.run(["ps", "-eo", "pid=,etimes=,comm=,args="], capture_output=True, text=True, timeout=10)
        rows = []
        for ln in r.stdout.splitlines():
            parts = ln.split(None, 3)
            if len(parts) == 4:
                started = (_now() - timedelta(seconds=int(parts[1]))).isoformat()
                rows.append({"pid": int(parts[0]), "name": Path(parts[2]).name + "", "cmd": parts[3], "started": started})
        return rows
    names = " or ".join(f"Name='{n}'" for n in _PROC_NAMES)
    ps = ("$ErrorActionPreference='SilentlyContinue';[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
          f"Get-CimInstance Win32_Process -Filter \"{names}\" | ForEach-Object {{ [pscustomobject]@{{ pid=$_.ProcessId;"
          " ppid=$_.ParentProcessId; name=$_.Name; cmd=$_.CommandLine; started=$_.CreationDate.ToUniversalTime().ToString('o') } }"
          " | ConvertTo-Json -Compress")
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                       timeout=20, creationflags=NOWIN)
    txt = r.stdout.decode("utf-8", "replace").strip()
    if not txt:
        return []
    d = json.loads(txt)
    return d if isinstance(d, list) else [d]


def processes():
    """The heavy work on this PC right now, whoever started it (a task, an agent, the owner)."""
    def read():
        try:
            rows = _procs_raw()
        except Exception as err:  # noqa: BLE001
            return {"error": str(err)[:200], "rows": []}
        out = []
        for p in rows:
            lab = _label(p.get("name", ""), p.get("cmd") or "")
            if not lab:
                continue
            try:
                secs = int((_now() - datetime.fromisoformat(p["started"].replace("Z", "+00:00"))).total_seconds())
            except (KeyError, ValueError, TypeError):
                secs = None
            out.append({"pid": p["pid"], "name": p["name"], "kind": lab[0], "what": lab[1], "running_s": secs,
                        "cmd": (p.get("cmd") or "")[:400]})
        out.sort(key=lambda x: (x["kind"] not in ("render", "voice", "encode"), -(x["running_s"] or 0)))
        return {"rows": out}
    return _cached("procs", 10, read)


# ---- film renders --------------------------------------------------------------------------------------------------

_TS = r"^\ufeff?(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)"
# send.log: "render 1-30 (GPU 77 C)"; chain.log (3D films): "render 602-1101 of 5544 (eevee), GPU 69 C"
_CHUNK = re.compile(_TS + r" render (\d+)-(\d+)(?: of (\d+))?(?: \(eevee\))?(?:,? \(?GPU (\d+|None) C\)?)?")
_GONE = re.compile(_TS + r" watchdog: chain pid \d+ gone at (\d+) frames")
_FROM = re.compile(_TS + r" resume render from frame (\d+)")


def _films_dirs():
    vdir = config.ROOT / "data" / "video"
    return list(vdir.glob("*/films/*")) if vdir.exists() else []


def _films():
    """[(film dir, profile)]: this repo's films plus every profile's 3D films_dir (a business repo's films, too)."""
    seen = {f.resolve(): (f, f.parent.parent.name) for f in _films_dirs()}
    try:
        from .video import blender3d
        for prof, d in blender3d.film_dirs():
            seen.setdefault(d.resolve(), (d, prof))
    except Exception:  # noqa: BLE001 (a broken profile mustn't hide the renders)
        pass
    return list(seen.values())


def _film_log(film):
    """The film's log: work/chain.log when a 3D render chain ran there (newer than send.log), else work/send.log."""
    logs = []
    for name in ("send.log", "chain.log"):
        f = film / "work" / name
        try:
            if name == "chain.log" and "chain started" not in f.read_text(encoding="utf-8", errors="replace"):
                continue                    # only `film3d save` wrote there: no chain ever ran
            logs.append((f.stat().st_mtime, f))
        except OSError:
            pass
    return max(logs) if logs else (None, None)


def _chain_crashes(lines, crashes, alive=True):
    """Every time the chain died with the PC: [{"at", "back", "frames", "cause", "resumed"}]. A Windows crash counts
    when the PC rebooted between two log lines while the chain was running (6008's "went down" time is the last
    heartbeat, up to a minute before the last log line, so the reboot time places it). Without a matching Windows
    crash, a watchdog "gone" line still counts (a restart or shutdown). alive=False: the chain is dead now, so a
    crash after the last line counts too (resumed None)."""
    out, prev, running = [], None, False
    unknown = "the chain stopped (PC restart, shutdown or crash)"

    def hit(after, before):
        for c in crashes:
            if (after is None or c["back"] > after) and (before is None or c["back"] <= before):
                return c
        return None
    for ln in lines:
        ln = ln.lstrip("\ufeff")
        t = re.match(_TS, ln)
        if not t:
            continue
        g = _GONE.match(ln)
        c = hit(prev, t.group(1)) if running or g else None
        if c or g:
            out.append({"at": c["at"] if c else None, "back": c["back"] if c else None,
                        "frames": int(g.group(2)) if g else None, "cause": c["cause"] if c else unknown,
                        "resumed": t.group(1) if (g or "chain started" in ln) else None})
        if "chain started" in ln:
            for o in out:                   # a crash followed by a pause gets resumed by this later start
                o["resumed"] = o["resumed"] or t.group(1)
            running = True
        elif "paused by hand" in ln or re.search(r"\sdone(;|$)|FAILED|gave up|sent to the review group", ln):
            running = False
        prev = t.group(1)
    if running and not alive:
        c = hit(prev, None)
        out.append({"at": c["at"] if c else prev, "back": c["back"] if c else None, "frames": None,
                    "cause": c["cause"] if c else unknown, "resumed": None})
    return out


def renders(hours=36, procs=None):
    """Film renders whose work/send.log changed in the last `hours`: frames done of total, chunk temperatures,
    seconds a frame, ETA, and whether a Blender or the render script is still alive for it."""
    procs = procs if procs is not None else processes().get("rows", [])
    cut = time.time() - hours * 3600
    out = []
    crashes = None
    for film, profile in _films():
        mtime, log = _film_log(film)
        if mtime is None or mtime < cut:
            continue
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        chunks = []
        for ln in lines:
            m = _CHUNK.match(ln)
            if m:
                chunks.append({"t": m.group(1), "from": int(m.group(2)), "to": int(m.group(3)),
                               "gpu_c": int(m.group(5)) if (m.group(5) or "").isdigit() else None,
                               "of": int(m.group(4)) if m.group(4) else None})
        # A film folder keeps old scripts from shorter cuts (render_and_send.ps1 "$total = 831" next to
        # resume_and_send.ps1 "$total = 4197"): the film's length is the largest total any script or chunk names.
        totals = [int(m) for s in film.glob("*.ps1")
                  for m in re.findall(r"\$total\s*=\s*(\d+)", s.read_text(encoding="utf-8", errors="replace"))]
        totals += [c["to"] for c in chunks] + [c["of"] for c in chunks if c["of"]]
        total = max(totals) if totals else None
        frames_dir = film / "out" / "full"
        done = len(list(frames_dir.glob("f_*.png"))) if frames_dir.exists() else 0
        last = next((ln.lstrip("\ufeff") for ln in reversed(lines) if ln.strip()), "")
        name = film.name
        alive = [p for p in procs if name in p.get("cmd", "") or (p["name"].lower() == "blender.exe" and p["kind"] == "render"
                                                                   and "scene_full" in p["cmd"] and _only_render(procs))]
        blender = any(p["name"].lower() == "blender.exe" for p in alive)
        script = any(p["name"].lower() in ("pwsh.exe", "powershell.exe") for p in alive)
        low = last.lower()
        if re.search(r"\bdone\s*$", low) or " sent" in low or low.startswith("sent:"):
            state = "done"
        elif "failed" in low and not (blender or script):
            state = "failed"
        elif blender:
            state = "rendering"
        elif script:
            state = "waiting"     # the script is alive between chunks: cooling below HOT_C or another Blender runs
        elif time.time() - mtime < 15 * 60:
            state = "finishing"
        else:
            state = "stopped"
        crashed = []
        if log.name == "chain.log":         # 3D render chain: its own states, and every crash it lived through
            from .video import blender3d
            crashes = pc_crashes() if crashes is None else crashes
            st = blender3d.chain_state(film)
            chain_alive = st["state"] != "running" or blender3d._pid_alive(st["pid"])
            if st["state"] in ("done", "failed", "paused"):
                state = st["state"]
            elif chain_alive:
                state = "rendering" if any(p["name"].lower() == "blender.exe" for p in procs) else "waiting"
            else:                           # the chain's process is gone and nothing in the log says why
                state = "crashed"
            crashed = _chain_crashes(lines, crashes, chain_alive)
            if state == "crashed" and crashed:
                crashed[-1]["frames"] = done
        run = _this_run(lines, chunks, total, done)
        rate, eta, finish = run["sec_per_frame"], None, None
        if rate and state in ("rendering", "waiting"):
            now = datetime.now()
            left_s = run["frames_left"] * rate - run["into_chunk_s"]
            eta = (now + timedelta(seconds=max(0, left_s))).isoformat(timespec="minutes")
            finish = (now + timedelta(seconds=max(0, left_s) + AFTER_RENDER_S)).isoformat(timespec="minutes")
        out.append({**_after(film, lines, profile), "film": name, "profile": profile, "state": state, "crashes": crashed,
                    "frames_done": done,
                    "frames_total": total, "sec_per_frame": rate, "eta_local": eta, "finish_local": finish,
                    "run": run, "chunks": chunks[-40:],
                    "log_tail": [ln.lstrip("\ufeff") for ln in lines[-12:]], "log": str(log),
                    "updated": datetime.fromtimestamp(mtime, timezone.utc).isoformat(timespec="seconds"),
                    "pids": [p["pid"] for p in alive]})
    out.sort(key=lambda r: (r["state"] not in ("rendering", "waiting", "finishing"), r["updated"]), reverse=False)
    return out


def _queued(profile, filename):
    """The queue row (date + status) that names this video file, or None."""
    try:
        from .publish.core import settings
        q = Path(settings(config.load(profile))["queue"])
        for ln in q.read_text(encoding="utf-8").splitlines():
            if filename in ln and ln.lstrip().startswith("|"):
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                return {"date": cells[0], "status": cells[-1][:160]}
    except Exception:  # noqa: BLE001 (a missing profile or queue just means "not queued")
        return None
    return None


def _after(film, lines, profile=None):
    """What happened after the frames: the finished video, the review message it went out as, the check, the queue."""
    outs = sorted((p for p in (film / "out").glob("*.mp4")
                   if not re.search(r"-(tg|preview|PREVIEW)\b|PREVIEW|-tg\.mp4$", p.name)),
                  key=lambda p: p.stat().st_mtime, reverse=True) if (film / "out").exists() else []
    video = None
    if outs:
        v = outs[0]
        video = {"file": v.name, "path": str(v), "mb": round(v.stat().st_size / 1048576, 1),
                 "made": datetime.fromtimestamp(v.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")}
    sent = None
    for ln in lines:
        m = re.search(r"\bmessage (\d+)", ln)
        if m and re.search(r"\bsent\b", ln, re.I):
            sent = int(m.group(1))
    check = None
    cl = film / "work" / "check.log"
    if cl.exists():
        txt = cl.read_text(encoding="utf-8", errors="replace")
        rep = re.search(r"^report: (.+)$", txt, re.M)
        check = {"fails": [ln.strip()[2:].split(":")[0].strip() for ln in txt.splitlines() if ln.startswith("❌")],
                 "warns": [ln.strip()[2:].split(":")[0].strip() for ln in txt.splitlines() if ln.startswith("⚠")],
                 "passes": sum(1 for ln in txt.splitlines() if ln.startswith("✅")),
                 "report": rep.group(1).strip() if rep else None}
    profile = profile or film.parent.parent.name
    return {"video": video, "sent_message": sent, "check": check,
            "queued": _queued(profile, video["file"]) if video else None}


AFTER_RENDER_S = 180    # compose + check + send after the last frame, about 3 min
_RUN_END = re.compile(r"render done|\bdone\b|FAILED|sent: message", re.I)
_RUN_RANGE = re.compile(r"re-render (\d+)-(\d+)")


def _this_run(lines, chunks, total, done):
    """The render going on now: the chunks after the last finished/failed run, the frame range it covers (a
    "re-render A-B" line, else first chunk to the film's total), how far it is and seconds a frame (average of
    its finished chunks, else the previous run's last chunk)."""
    cut = 0
    for i, ln in enumerate(lines):
        if _RUN_END.search(ln) and not _CHUNK.match(ln):
            cut = i + 1
    rest = lines[cut:]
    mine = [c for c in chunks if any(ln.lstrip("\ufeff").startswith(c["t"]) for ln in rest)]
    rng = next((_RUN_RANGE.search(ln) for ln in rest if _RUN_RANGE.search(ln)), None)
    if not mine:
        return {"from": None, "to": None, "frames_done": done, "frames_total": total, "frames_left": 0,
                "into_chunk_s": 0, "sec_per_frame": None}
    a = int(rng.group(1)) if rng else mine[0]["from"]
    b = int(rng.group(2)) if rng else (total or mine[-1]["to"])
    ts = [datetime.fromisoformat(c["t"]) for c in mine]
    rates = [(ts[i + 1] - ts[i]).total_seconds() / (mine[i]["to"] - mine[i]["from"] + 1) for i in range(len(mine) - 1)]
    if not rates and len(chunks) >= 2:      # first chunk of a new run: use the last finished chunk before it
        k = chunks.index(mine[0])
        if k >= 1:
            prev = (datetime.fromisoformat(chunks[k]["t"]) - datetime.fromisoformat(chunks[k - 1]["t"])).total_seconds()
            rates = [prev / (chunks[k - 1]["to"] - chunks[k - 1]["from"] + 1)]
    rate = round(sum(rates[-4:]) / len(rates[-4:]), 1) if rates else None
    into = max(0.0, (datetime.now() - ts[-1]).total_seconds())
    cur_done = int(into / rate) if rate else 0
    cur_size = mine[-1]["to"] - mine[-1]["from"] + 1
    done_run = (mine[-1]["from"] - a) + min(cur_size, cur_done)
    return {"from": a, "to": b, "frames_done": done_run, "frames_total": b - a + 1,
            "frames_left": b - mine[-1]["from"] + 1, "into_chunk_s": int(into), "sec_per_frame": rate}


def _only_render(procs):
    """A Blender render's own command line has a relative path (-P scene_full.py): match it to a film only when it is
    the one background Blender running."""
    return sum(1 for p in procs if p["name"].lower() == "blender.exe" and p["kind"] == "render") == 1


# ---- scheduled tasks -----------------------------------------------------------------------------------------------

def tasks(upcoming=6):
    """Windows Task Scheduler, through scripts/tasks.ps1 list: running now, due next, finished in the last 24 h."""
    if os.name != "nt":
        return {"available": False, "error": "Task Scheduler is Windows only"}

    def read():
        script = config.ROOT / "scripts" / "tasks.ps1"
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                "-File", str(script), "list"], capture_output=True, timeout=40, creationflags=NOWIN,
                               cwd=str(config.ROOT))
            d = json.loads(r.stdout.decode("utf-8-sig", "replace"))
        except Exception as err:  # noqa: BLE001
            return {"available": True, "error": str(err)[:200]}
        now = _now()
        rows = []
        for t in d.get("tasks", []):
            rows.append({k: t.get(k) for k in ("name", "kind", "profile", "job", "state", "next_run", "last_run",
                                               "last_result", "what")} | {"log_tail": (t.get("log_tail") or [])[-8:]})
        running = [t for t in rows if (t["state"] or "").lower() == "running"]
        ready = [t for t in rows if (t["state"] or "").lower() == "ready" and t.get("next_run")]
        ready.sort(key=lambda t: t["next_run"])

        def recent(t):
            d = _iso(t.get("last_run"))
            return bool(d and d > now - timedelta(hours=24))
        done = sorted([t for t in rows if (t["state"] or "").lower() != "running" and recent(t)],
                      key=lambda t: t["last_run"], reverse=True)
        return {"available": True, "running": running, "next": ready[:upcoming], "recent": done[:10],
                "paused": sum(1 for t in rows if (t["state"] or "").lower() == "disabled"), "total": len(rows)}
    return _cached("tasks", 30, read)


# ---- PC crashes ----------------------------------------------------------------------------------------------------
# The owner wants to SEE every crash (2026-12-18, after two blue screens mid-render): Windows logs the reboot with the
# blue-screen code (Kernel-Power 41) and the time it went down (EventLog 6008).

_BUGCHECK = {
    0: "the PC froze or lost power (no blue screen)",
    0x113: "graphics driver crash (blue screen 0x113)",
    0x116: "graphics driver stopped responding (blue screen 0x116)",
    0x117: "graphics driver timeout (0x117)",
    0x124: "hardware error (blue screen 0x124: CPU, memory or overheating)",
    0x9F: "power/driver error (blue screen 0x9F)",
    0x133: "a driver hung the PC (blue screen 0x133)",
}
_CRASH_PS = r"""
$ev = Get-WinEvent -FilterHashtable @{LogName='System';Id=41,6008;StartTime=(Get-Date).AddDays(-%d)} -ErrorAction SilentlyContinue
@($ev | ForEach-Object { [pscustomobject]@{ id = $_.Id; t = $_.TimeCreated.ToString('s');
   p = @($_.Properties | Select-Object -First 2 | ForEach-Object { "$($_.Value)" }) } }) | ConvertTo-Json -Compress
"""


def _crash_time(p):
    """EventLog 6008's own "6:51:46 PM" + "‎12/‎18/‎2026" (with invisible marks) → ISO, or None."""
    s = re.sub(r"[^0-9/:.\- APMapm]", "", " ".join(p[1:2] + p[:1])).strip()
    for f in ("%m/%d/%Y %I:%M:%S %p", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S"):
        try:
            return datetime.strptime(s, f).isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def _parse_crashes(events):
    """Pair each Kernel-Power 41 (reboot, blue-screen code in its first value) with the 6008 written right after it."""
    k41 = sorted((e for e in events if e["id"] == 41), key=lambda e: e["t"])
    e6008 = [e for e in events if e["id"] == 6008]
    out = []
    for e in k41:
        back = datetime.fromisoformat(e["t"])
        code = int((e.get("p") or ["0"])[0] or 0)
        at = None
        for x in e6008:
            if abs((datetime.fromisoformat(x["t"]) - back).total_seconds()) <= 300:
                at = _crash_time(x.get("p") or [])
        out.append({"at": at, "back": e["t"], "code": f"0x{code:X}",
                    "cause": _BUGCHECK.get(code, f"blue screen 0x{code:X}")})
    return sorted(out, key=lambda c: c["back"], reverse=True)


def pc_crashes(days=7):
    """Unexpected shutdowns, newest first: [{"at": when it went down (local), "back": when it rebooted, "code", "cause"}]."""
    if os.name != "nt":
        return []

    def read():
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _CRASH_PS % days],
                               capture_output=True, text=True, timeout=30, creationflags=NOWIN)
            ev = json.loads(r.stdout or "[]")
            return _parse_crashes(ev if isinstance(ev, list) else [ev])
        except (OSError, ValueError, subprocess.SubprocessError):
            return []
    return _cached("crashes", 120, read)


def crash_between(after, before, crashes=None):
    """The PC crash that went down after `after` and rebooted by `before` (ISO local times; None = open-ended)."""
    for c in (pc_crashes() if crashes is None else crashes):
        down = c["at"] or c["back"]
        if (after is None or down >= after) and (before is None or c["back"] <= before):
            return c
    return None


# ---- all of it -----------------------------------------------------------------------------------------------------

def status():
    g = sample()
    pr = processes()
    return {"gpu": g, "gpu_history": gpu_history(6), "hot_c": HOT_C, "processes": pr,
            "renders": renders(procs=pr.get("rows", [])), "tasks": tasks(), "pc_crashes": pc_crashes()}
