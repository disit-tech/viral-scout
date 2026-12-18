"""3D films in Blender for the unattended film job (owner, 2026-12-12: whole films are 3D, 2D only inside them).

  film3d stills <dir> --frames 30,240,600     preview stills of the film's scene_full.py → <dir>/work/stills/
  film3d render <dir> [--eevee] [--chunk N]   start the render chain in the background (returns at once)
  film3d chain  <dir> [--eevee] [--chunk N]   the chain itself: render (resumes) → smooth_cuts → compose → check →
                                              transcribe → send to the review group → queue row ✅

The PC stays awake for the whole chain, until the master is sent (owner, 2026-12-17: "only if video is done and
sent to telegram you can sleep the pc"); only then do the normal sleep rules apply again. Nothing shuts the PC down.
--eevee passes --eevee to scene_full.py (a scene that supports it: ~1.8 s a frame against ~14.5 s in Cycles on the
laptop GPU, kitchen-remodel-stages-3d, 2026-12-17). --chunk N renders N frames per Blender session and waits for the
GPU to cool below 80 C before each chunk, with 3 tries per chunk: one long session on this GPU slowed to minutes a frame
at 97 C and then crashed (2026-12-13). Long films want both. The options are kept in work/render.json, so a plain
`film3d render <dir>` resumes with them.
  film3d status <dir>                         the chain's log
  film3d save <dir>                           save the film's scene as a .blend in the business's Blender library

Blender library (owner, 2026-12-17: "are you saving blender projects to reuse in future? i recommend you to do so"):
every film's built scene is saved to <films_dir>/../blender-library/<slug>.blend with an inventory (<slug>.json) and
an index (README.md: rooms, objects by group, materials, how to append them). The chain saves it after the send, so
each finished film lands there; `film3d save` does it by hand. A new film appends what it needs from there
(bpy.data.libraries.load) instead of coding the room again.

<dir> is a 3D film folder made with `film new <slug> --from <a 3D film>`: scene_full.py (Blender, writes labels.json),
smooth_cuts.py (dissolves at the cuts), compose.py (overlay, captions, sound → out/<slug>-film.mp4). docs/video.md#3d-cutaway-films.
A render takes hours: the job queues the film as "⏳ rendering" and the chain flips the row to ✅ when the master is
checked and sent. One GPU: the chain waits while any other Blender runs.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BLENDER = os.environ.get("VIRAL_SCOUT_BLENDER") or r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
RENDERING = "⏳ rendering (3D)"
HOT_C = 80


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


def options(d: Path, eevee=None, chunk=None) -> dict:
    """Render options for this film: given ones are saved to work/render.json, missing ones come from it."""
    f = d / "work" / "render.json"
    saved = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    opts = {"eevee": bool(saved.get("eevee", False)) if eevee is None else bool(eevee),
            "chunk": int(saved.get("chunk", 0)) if chunk is None else int(chunk)}
    if opts != saved:
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(opts), encoding="utf-8")
    return opts


def start(profile: str, d: Path, eevee=None, chunk=None) -> int:
    """The chain in its own process, outside the job's process tree, so it outlives the job (hours)."""
    _need(d)
    options(d, eevee, chunk)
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


def _gpu_temp():
    """The GPU temperature in C from nvidia-smi, or None (no NVIDIA tool)."""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=20)
        return int(r.stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def _frames_on_disk(full: Path) -> list:
    return [int(re.sub(r"\D", "", p.stem)) for p in full.glob("f_*.png")]


def _total_frames(d: Path, extra: list) -> int:
    """Build the scene once (--check) and read its "frames N" line."""
    r = subprocess.run([BLENDER, "-b", "-P", "scene_full.py", "--", "out/full", "--check", *extra], cwd=d,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    m = re.search(r"\bframes (\d+)", r.stdout or "")
    if not m:
        raise RuntimeError("scene_full.py --check printed no 'frames N' line (see its output)")
    return int(m.group(1))


def _render(d: Path, opts: dict, wait) -> None:
    full = d / "out" / "full"
    full.mkdir(parents=True, exist_ok=True)
    extra = ["--eevee"] if opts["eevee"] else []
    done = _frames_on_disk(full)
    frm = max(done) + 1 if done else 1
    if not opts["chunk"]:
        _log(d, f"render from frame {frm}" + (" (eevee)" if extra else ""))
        _run(d, [BLENDER, "-b", "-P", "scene_full.py", "--", "out/full", "--from", str(frm), *extra], "render")
        return
    total = _total_frames(d, extra)
    while frm <= total:
        to = min(frm + opts["chunk"] - 1, total)
        for attempt in range(3):
            while _blender_running() or (_gpu_temp() or 0) >= HOT_C:   # one GPU, and let it cool between chunks
                wait(30)
            _log(d, f"render {frm}-{to} of {total}" + (" (eevee)" if extra else "") + f", GPU {_gpu_temp()} C")
            try:
                _run(d, [BLENDER, "-b", "-P", "scene_full.py", "--", "out/full", "--from", str(frm), "--to", str(to), *extra], "render")
                break
            except RuntimeError as e:
                if attempt == 2:
                    raise RuntimeError(f"blender failed 3 times on {frm}-{to}: {e}")
                _log(d, f"{e}; retry after a cool-down")
                wait(120)
        done = _frames_on_disk(full)
        nxt = max(done) + 1 if done else 1
        if nxt <= frm:
            raise RuntimeError(f"no new frames from {frm} (does scene_full.py write f_####.png to out/full?)")
        frm = nxt


def _run(d: Path, cmd: list, name: str) -> None:
    with open(d / "work" / f"{name}.log", "w", encoding="utf-8") as fh:
        code = subprocess.run(cmd, cwd=d, stdout=fh, stderr=subprocess.STDOUT,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8")).returncode
    if code:
        raise RuntimeError(f"{name} exit {code} (see work/{name}.log)")


def chain(cfg: dict, profile: str, d: Path, wait=time.sleep, eevee=None, chunk=None) -> int:
    from .. import activity
    from ..publish import auto, core, notify
    _need(d)
    py = [sys.executable, "-m", "viral_scout"]
    mp4 = master(d)
    opts = options(d, eevee, chunk)
    try:
        with activity.keep_awake():          # held until the master is sent: the PC must not sleep mid-chain
            waited = 0
            while _blender_running():          # one GPU: wait for any other render (or a still) to finish
                wait(60)
                waited += 1
            if waited:
                _log(d, f"GPU free after {waited} min")
            _render(d, opts, wait)
            _log(d, f"render done, {len(list((d / 'out' / 'full').glob('f_*.png')))} frames")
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
            try:                                # the owner wants every film's scene kept for reuse; never fails the chain
                save(d, eevee=bool(opts.get("eevee")))
            except Exception as e:  # noqa: BLE001
                _log(d, f"not saved to the Blender library: {e}")
            _log(d, "done; sleep allowed again")
            return 0
    except Exception as e:  # noqa: BLE001 (the owner hears about every failed chain)
        _log(d, f"FAILED: {e}")
        try:
            notify.alert(cfg, "3D film render", [f"{d.name}: {e}", f"log: {d / 'work' / 'chain.log'}",
                                                 f"resume: python -m viral_scout video {profile} film3d render {d}"])
        except Exception:  # noqa: BLE001
            pass
        return 1


# ── the Blender library: one saved .blend per film + an index, to reuse rooms, objects and materials ──
_INVENTORY = r"""
import bpy, json, re, sys
out = sys.argv[sys.argv.index("--") + 1]
groups = {}
for o in bpy.data.objects:
    if o.type not in ("MESH", "EMPTY", "LIGHT", "CAMERA") or o.name.endswith("_root"):
        continue
    g = re.split(r"[ .0-9_-]", o.name.strip())[0].lower() or o.name.lower()
    groups.setdefault(g, []).append(o.name)
json.dump({"objects": len(bpy.data.objects), "frames": bpy.context.scene.frame_end,
           "groups": {k: sorted(v)[:12] + ([f"... {len(v) - 12} more"] if len(v) > 12 else []) for k, v in sorted(groups.items())},
           "materials": sorted(m.name for m in bpy.data.materials if m.users),
           "images": sorted(i.name for i in bpy.data.images if i.users and i.source == "FILE")},
          open(out, "w", encoding="utf-8"), indent=1)
"""


def library_dir(d: Path) -> Path:
    return d.parent.parent / "blender-library"


def save(d: Path, eevee: bool = False) -> Path:
    """Build the film's scene once and keep it as a .blend in the library, with its inventory and the index."""
    _need(d)
    if "--save" not in (d / "scene_full.py").read_text(encoding="utf-8", errors="replace"):
        raise RuntimeError("scene_full.py has no --save option (it must end with bpy.ops.wm.save_as_mainfile on --save)")
    (d / "work").mkdir(exist_ok=True)
    _run(d, [BLENDER, "-b", "-P", "scene_full.py", "--", "out/full", "--check", "--save", *(["--eevee"] if eevee else [])], "save")
    src = d / "work" / "scene.blend"
    if not src.exists():
        raise RuntimeError("scene_full.py --save wrote no work/scene.blend")
    lib = library_dir(d)
    lib.mkdir(parents=True, exist_ok=True)
    dst = lib / f"{d.name}.blend"
    shutil.copy2(src, dst)
    _run(d, [BLENDER, "-b", str(dst), "--python-expr", _INVENTORY, "--", str(lib / f"{d.name}.json")], "inventory")
    write_index(lib)
    _log(d, f"saved to the Blender library: {dst}")
    return dst


def write_index(lib: Path) -> Path:
    lines = ["# Blender library", "",
             "One built scene per 3D film (saved by `film3d save` and after every render chain). Reuse a room, an object or a",
             "material in a new film's scene_full.py instead of coding it again:", "",
             "```python",
             'with bpy.data.libraries.load(r"<library>/<film>.blend", link=False) as (src, dst):',
             '    dst.objects = [n for n in src.objects if n.startswith(("carcass", "upper", "door"))]   # or dst.materials = [...]',
             "for o in dst.objects:",
             "    bpy.context.collection.objects.link(o)",
             "```", "",
             "Animation keys come along with the objects: clear them (`o.animation_data_clear()`) before keying your own.", ""]
    for inv in sorted(lib.glob("*.json")):
        try:
            data = json.loads(inv.read_text(encoding="utf-8"))
        except ValueError:
            continue
        blend = inv.with_suffix(".blend")
        if not blend.exists():
            continue
        lines += [f"## {inv.stem}", "",
                  f"`{blend.name}` · {blend.stat().st_size / 2**20:.0f} MB · {data.get('objects', '?')} objects · {data.get('frames', '?')} frames · "
                  f"saved {datetime.fromtimestamp(blend.stat().st_mtime):%Y-%m-%d}", "",
                  "Objects by group: " + "; ".join(f"**{g}** ({len(v)})" for g, v in data.get("groups", {}).items()), "",
                  "Materials: " + ", ".join(data.get("materials", [])), ""]
    idx = lib / "README.md"
    idx.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return idx
