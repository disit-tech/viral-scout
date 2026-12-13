"""3D films in Blender for the unattended film job (owner, 2026-12-12: whole films are 3D, 2D only inside them).

  film3d stills <dir> --frames 30,240,600     preview stills of the film's scene_full.py → <dir>/work/stills/
  film3d render <dir>                         start the render chain in the background (returns at once)
  film3d chain  <dir>                         the chain itself: render (resumes) → smooth_cuts → compose → check →
                                              transcribe → send to the review group → queue row ✅
  film3d status <dir>                         the chain's log

<dir> is a 3D film folder made with `film new <slug> --from <a 3D film>`: scene_full.py (Blender, writes labels.json),
smooth_cuts.py (dissolves at the cuts), compose.py (overlay, captions, sound → out/<slug>-film.mp4). docs/video.md#3d-cutaway-films.
A render takes hours: the job queues the film as "⏳ rendering" and the chain flips the row to ✅ when the master is
checked and sent. One GPU: the chain waits while any other Blender runs.
"""
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BLENDER = os.environ.get("VIRAL_SCOUT_BLENDER") or r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
RENDERING = "⏳ rendering (3D)"


def _log(d: Path, msg: str) -> None:
    (d / "work").mkdir(exist_ok=True)
    with open(d / "work" / "chain.log", "a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now():%Y-%m-%dT%H:%M:%S} {msg}\n")


def _need(d: Path) -> None:
    missing = [f for f in ("scene_full.py", "compose.py") if not (d / f).exists()]
    if missing:
        raise SystemExit(f"error: not a 3D film folder (missing {', '.join(missing)}): {d}")


def master(d: Path) -> Path:
    return d / "out" / f"{d.name}-film.mp4"


def stills(d: Path, frames: str) -> int:
    _need(d)
    if not re.fullmatch(r"\d+(,\d+)*", frames):
        raise SystemExit("error: --frames is a comma list of frame numbers, e.g. 30,240,600")
    out = d / "work" / "stills"
    out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([BLENDER, "-b", "-P", "scene_full.py", "--", str(out), "--preview", "--frames", frames],
                       cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        print((r.stdout + r.stderr)[-3000:], file=sys.stderr)
        return r.returncode
    for n in frames.split(","):
        p = out / f"still_{int(n):04d}.png"
        print(p if p.exists() else f"missing: {p}")
    return 0


def start(profile: str, d: Path) -> int:
    """The chain in its own process, outside the job's process tree, so it outlives the job (hours)."""
    _need(d)
    flags = 0
    if sys.platform == "win32":
        # CREATE_NO_WINDOW, not DETACHED_PROCESS: a detached python gives every child (blender, ffmpeg) a new visible console.
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | 0x01000000   # CREATE_BREAKAWAY_FROM_JOB
    cmd = [sys.executable, "-m", "viral_scout", "video", profile, "film3d", "chain", str(d)]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    root = Path(__file__).resolve().parents[2]
    try:
        p = subprocess.Popen(cmd, cwd=root, env=env, creationflags=flags, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except OSError:     # the job object refuses breakaway: start without it
        p = subprocess.Popen(cmd, cwd=root, env=env, creationflags=flags & ~0x01000000, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    _log(d, f"chain started (pid {p.pid})")
    print(f"render chain started (pid {p.pid}); log: {d / 'work' / 'chain.log'}")
    return 0


def status(d: Path) -> int:
    log = d / "work" / "chain.log"
    print(log.read_text(encoding="utf-8")[-3000:] if log.exists() else "no chain log yet")
    frames = len(list((d / "out" / "full").glob("f_*.png"))) if (d / "out" / "full").exists() else 0
    print(f"frames rendered: {frames}")
    return 0


def _blender_running() -> bool:
    if sys.platform != "win32":
        return False
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/NH"], capture_output=True, text=True)
    return "blender.exe" in r.stdout.lower()


def _run(d: Path, cmd: list, name: str) -> None:
    with open(d / "work" / f"{name}.log", "w", encoding="utf-8") as fh:
        code = subprocess.run(cmd, cwd=d, stdout=fh, stderr=subprocess.STDOUT,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8")).returncode
    if code:
        raise RuntimeError(f"{name} exit {code} (see work/{name}.log)")


def chain(cfg: dict, profile: str, d: Path, wait=time.sleep) -> int:
    from .. import activity
    from ..publish import auto, core, notify
    _need(d)
    py = [sys.executable, "-m", "viral_scout"]
    mp4 = master(d)
    try:
        with activity.keep_awake():
            waited = 0
            while _blender_running():          # one GPU: wait for any other render (or a still) to finish
                wait(60)
                waited += 1
            if waited:
                _log(d, f"GPU free after {waited} min")
            full = d / "out" / "full"
            full.mkdir(parents=True, exist_ok=True)
            done = [int(re.sub(r"\D", "", p.stem)) for p in full.glob("f_*.png")]
            frm = max(done) + 1 if done else 1
            _log(d, f"render from frame {frm}")
            _run(d, [BLENDER, "-b", "-P", "scene_full.py", "--", "out/full", "--from", str(frm)], "render")
            _log(d, f"render done, {len(list(full.glob('f_*.png')))} frames")
            if (d / "smooth_cuts.py").exists():
                _run(d, [sys.executable, "smooth_cuts.py"], "smooth")
                _log(d, "transitions smoothed")
            _run(d, [sys.executable, "compose.py"], "compose")
            if not mp4.exists():
                raise RuntimeError(f"compose wrote no {mp4.name}")
            _log(d, f"master ready, {mp4.stat().st_size // 2**20} MB")
            chk = subprocess.run(py + ["check", profile, str(mp4)], capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            (d / "work" / "check.log").write_text(chk.stdout + chk.stderr, encoding="utf-8")
            bad = [l for l in chk.stdout.splitlines() if l.startswith("❌")]
            if bad:
                raise RuntimeError("check failed: " + "; ".join(bad))
            _run(d, py + ["video", profile, "transcribe", str(mp4), "--out", str(d / "out" / f"{d.name}-final.txt"), "--force"], "transcribe")
            cap = d / "work" / "send-caption.txt"
            text = cap.read_text(encoding="utf-8").strip() if cap.exists() else f"🎬 3D film {d.name}: watch it with sound."
            _run(d, py + ["notes", profile, "send", str(mp4), text, "--tags", "film"], "send")
            _log(d, "sent to the review group")
            s = core.settings(cfg)
            row = next((r for r in core.read_queue(s["queue"]) if mp4.name in r.get("video", "")), None)
            if row and RENDERING in row.get("status", ""):
                auto.set_status(s["queue"], mp4.name, "✅ auto" if s["approval"] == "auto" else "👀 rendered, waiting for ✅")
                _log(d, "queue row ready")
            _log(d, "done")
            return 0
    except Exception as e:  # noqa: BLE001 (the owner hears about every failed chain)
        _log(d, f"FAILED: {e}")
        try:
            notify.alert(cfg, "3D film render", [f"{d.name}: {e}", f"log: {d / 'work' / 'chain.log'}",
                                                 f"resume: python -m viral_scout video {profile} film3d render {d}"])
        except Exception:  # noqa: BLE001
            pass
        return 1
