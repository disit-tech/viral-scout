"""The 3D render chain: flips a ⏳ rendering queue row to ✅ only after the master is checked and sent."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from viral_scout.video import blender3d  # noqa: E402


def _film(tmp):
    d = tmp / "my-film"
    (d / "out" / "full").mkdir(parents=True)
    (d / "scene_full.py").write_text("", encoding="utf-8")
    (d / "compose.py").write_text("", encoding="utf-8")
    return d


def _queue(tmp, d):
    q = tmp / "queue.md"
    q.write_text("| Date | Title | Video | Script | Status |\n|---|---|---|---|---|\n"
                 f"| 2026-12-18 | My film | `{d / 'out' / 'my-film-film.mp4'}` | s | {blender3d.RENDERING} |\n", encoding="utf-8")
    return q


def _patch(monkeypatch, tmp, d, q, check_out="✅ Length: ok\n"):
    import subprocess
    from viral_scout.publish import core
    calls = []

    def fake_run(cmd, cwd=None, **kw):
        calls.append([str(c) for c in cmd])
        if "compose.py" in cmd:
            blender3d.master(d).write_bytes(b"x")
        return subprocess.CompletedProcess(cmd, 0, stdout=check_out if "check" in cmd else "", stderr="")
    monkeypatch.setattr(blender3d.subprocess, "run", fake_run)
    monkeypatch.setattr(blender3d, "_blender_running", lambda: False)
    monkeypatch.setattr(core, "settings", lambda cfg: {"queue": str(q), "approval": "auto"})
    return calls


def test_chain_readies_the_queue_row(tmp_path, monkeypatch):
    d = _film(tmp_path)
    (d / "out" / "full" / "f_0007.png").write_bytes(b"")
    q = _queue(tmp_path, d)
    calls = _patch(monkeypatch, tmp_path, d, q)
    assert blender3d.chain({"name": "demo"}, "demo", d, wait=lambda s: None) == 0
    render = next(c for c in calls if "scene_full.py" in c)       # (activity may query nvidia-smi first)
    assert "--from" in render and render[render.index("--from") + 1] == "8"   # resumes after the last frame
    assert any("send" in c for c in calls)
    assert "✅ auto" in q.read_text(encoding="utf-8")
    assert "done" in (d / "work" / "chain.log").read_text(encoding="utf-8")


def test_failed_check_keeps_the_row_and_alerts(tmp_path, monkeypatch):
    from viral_scout.publish import notify
    d = _film(tmp_path)
    q = _queue(tmp_path, d)
    calls = _patch(monkeypatch, tmp_path, d, q, check_out="❌ Audio complete: holes\n")
    alerts = []
    monkeypatch.setattr(notify, "alert", lambda cfg, title, lines, now=None: alerts.append(lines))
    assert blender3d.chain({"name": "demo"}, "demo", d, wait=lambda s: None) == 1
    assert blender3d.RENDERING in q.read_text(encoding="utf-8")
    assert not any("send" in c for c in calls)
    assert alerts and "check failed" in alerts[0][0]


def test_chunked_eevee_render_resumes_in_chunks_and_keeps_options(tmp_path, monkeypatch):
    import subprocess
    from viral_scout.publish import core
    d = _film(tmp_path)
    (d / "out" / "full" / "f_0003.png").write_bytes(b"")
    q = _queue(tmp_path, d)
    calls, temps = [], iter([85, 70])

    def fake_run(cmd, cwd=None, **kw):
        cmd = [str(c) for c in cmd]
        calls.append(cmd)
        if "--check" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="duration 0.4 frames 12\n", stderr="")
        if "--to" in cmd:
            for f in range(int(cmd[cmd.index("--from") + 1]), int(cmd[cmd.index("--to") + 1]) + 1):
                (d / "out" / "full" / f"f_{f:04d}.png").write_bytes(b"")
        if "compose.py" in cmd:
            blender3d.master(d).write_bytes(b"x")
        return subprocess.CompletedProcess(cmd, 0, stdout="✅ ok\n" if "check" in cmd else "", stderr="")
    monkeypatch.setattr(blender3d.subprocess, "run", fake_run)
    monkeypatch.setattr(blender3d, "_chunk", lambda d, cmd, full, frm, wait: fake_run(cmd) and "")
    monkeypatch.setattr(blender3d, "_blender_running", lambda: False)
    monkeypatch.setattr(blender3d, "_gpu_temp", lambda: next(temps, 60))
    monkeypatch.setattr(core, "settings", lambda cfg: {"queue": str(q), "approval": "auto"})
    waits = []
    assert blender3d.chain({"name": "demo"}, "demo", d, wait=waits.append, eevee=True, chunk=5) == 0
    renders = [c for c in calls if "--to" in c]
    assert [(c[c.index("--from") + 1], c[c.index("--to") + 1]) for c in renders] == [("4", "8"), ("9", "12")]
    assert all("--eevee" in c for c in renders)
    assert waits == [30]                                   # waited once for the hot GPU (85 C)
    assert blender3d.options(d) == {"eevee": True, "chunk": 5}   # a plain resume keeps the options
    log = (d / "work" / "chain.log").read_text(encoding="utf-8")
    assert "sent to the review group" in log and log.rstrip().endswith("sleep allowed again")


def test_save_keeps_the_scene_in_the_blender_library(tmp_path, monkeypatch):
    import json
    import subprocess
    films = tmp_path / "films"
    d = films / "my-film"
    (d / "out" / "full").mkdir(parents=True)
    (d / "scene_full.py").write_text("if '--save' in ARGS: save()", encoding="utf-8")
    (d / "compose.py").write_text("", encoding="utf-8")
    calls = []

    def fake_run(cmd, cwd=None, **kw):
        cmd = [str(c) for c in cmd]
        calls.append(cmd)
        if "--save" in cmd:
            (d / "work").mkdir(exist_ok=True)
            (d / "work" / "scene.blend").write_bytes(b"BLENDER")
        if "--python-expr" in cmd:
            Path(cmd[-1]).write_text(json.dumps({"objects": 3, "frames": 90, "groups": {"carcass": ["carcass -1.6"]},
                                                 "materials": ["cabinet paint"]}), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
    monkeypatch.setattr(blender3d.subprocess, "run", fake_run)
    dst = blender3d.save(d)
    assert dst == tmp_path / "blender-library" / "my-film.blend" and dst.read_bytes() == b"BLENDER"
    assert any("--check" in c and "--save" in c for c in calls)            # built once, not rendered
    idx = (tmp_path / "blender-library" / "README.md").read_text(encoding="utf-8")
    assert "## my-film" in idx and "**carcass** (1)" in idx and "cabinet paint" in idx and "libraries.load" in idx


def test_save_refuses_a_scene_without_save(tmp_path):
    import pytest
    d = _film(tmp_path)
    with pytest.raises(RuntimeError, match="--save"):
        blender3d.save(d)


# ── the watchdog: a chain that died with the PC is resumed by the notes job ──

def _chain_log(d, *lines):
    (d / "work").mkdir(exist_ok=True)
    (d / "work" / "chain.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_chain_state_reads_the_last_run(tmp_path):
    d = _film(tmp_path)
    _chain_log(d, "2026-12-17T10:00:00 chain started (pid 11)", "2026-12-17T12:00:00 sent to the review group",
               "2026-12-17T12:00:01 done; sleep allowed again", "2026-12-17T23:05:43 chain started (pid 4356)",
               "2026-12-18T00:18:15 render 501-1000 of 5544 (eevee), GPU 79 C")
    st = blender3d.chain_state(d)
    assert st["state"] == "running" and st["pid"] == 4356 and st["started"] == "2026-12-17T23:05:43"
    _chain_log(d, "2026-12-14T17:00:00 chain started (pid 5)", "2026-12-14T17:48:30 done")
    assert blender3d.chain_state(d)["state"] == "done"
    _chain_log(d, "2026-12-14T17:00:00 chain started (pid 5)", "2026-12-14T17:10:00 FAILED: check failed")
    assert blender3d.chain_state(d)["state"] == "failed"
    _chain_log(d, "2026-12-17T23:14:05 saved to the Blender library: x.blend")
    assert blender3d.chain_state(d) is None


def _watch(monkeypatch, dirs, alive):
    from viral_scout import config
    from viral_scout import machine
    monkeypatch.setattr(config, "load", lambda name: {"name": name})
    monkeypatch.setattr(machine, "pc_crashes", lambda days=7: [
        {"at": "2026-12-18T00:23:36", "back": "2026-12-18T15:31:26", "code": "0x113",
         "cause": "graphics driver crash (blue screen 0x113)"}])
    started, alerts = [], []
    out = blender3d.watch(dirs, alive=alive, start_fn=lambda prof, d: started.append((prof, d)),
                          alert=lambda cfg, title, lines: alerts.append(lines))
    return out, started, alerts


def test_watch_resumes_a_dead_chain_and_alerts(tmp_path, monkeypatch):
    d = _film(tmp_path)
    for n in range(1, 602):
        (d / "out" / "full" / f"f_{n:04d}.png").write_bytes(b"")
    _chain_log(d, "2026-12-17T23:05:43 chain started (pid 4356)", "2026-12-18T00:18:15 render 501-1000 of 5544")
    out, started, alerts = _watch(monkeypatch, [("demo", d)], alive=lambda pid: False)
    assert started == [("demo", d)]
    msg = " ".join(alerts[0])     # the owner sees that it crashed, when, why, and that it went on
    assert "crashed at 2026-12-18 00:23" in msg and "0x113" in msg and "601 frames" in msg and "resumed" in msg
    assert "watchdog: chain pid 4356 gone at 601 frames" in (d / "work" / "chain.log").read_text(encoding="utf-8")


def test_watch_waits_while_any_chain_is_alive(tmp_path, monkeypatch):
    dead, live = _film(tmp_path / "a"), _film(tmp_path / "b")
    _chain_log(dead, "2026-12-17T23:05:43 chain started (pid 1)")
    _chain_log(live, "2026-12-18T16:09:48 chain started (pid 2)")
    out, started, alerts = _watch(monkeypatch, [("p", dead), ("q", live)], alive=lambda pid: pid == 2)
    assert out == [] and started == [] and alerts == []


def test_watch_gives_up_on_a_chain_that_keeps_dying_at_the_same_frame(tmp_path, monkeypatch):
    d = _film(tmp_path)
    (d / "out" / "full" / "f_0010.png").write_bytes(b"")
    _chain_log(d, "2026-12-18T01:00:00 chain started (pid 1)",
               "2026-12-18T02:00:00 watchdog: chain pid 1 gone at 1 frames (x); resuming",
               "2026-12-18T02:00:00 chain started (pid 2)",
               "2026-12-18T03:00:00 watchdog: chain pid 2 gone at 1 frames (x); resuming",
               "2026-12-18T03:00:00 chain started (pid 3)")
    out, started, alerts = _watch(monkeypatch, [("p", d)], alive=lambda pid: False)
    assert started == [] and "not resuming" in alerts[0][0]
    assert blender3d.chain_state(d)["state"] == "failed"          # the next watch leaves it alone


def test_a_later_chain_waits_for_an_earlier_live_one(tmp_path, monkeypatch):
    first, second = _film(tmp_path / "a"), _film(tmp_path / "b")
    _chain_log(first, "2026-12-18T16:09:48 chain started (pid 1924)")
    _chain_log(second, "2026-12-18T16:40:00 chain started (pid 999)")
    monkeypatch.setattr(blender3d, "film_dirs", lambda: [("p", first), ("q", second)])
    monkeypatch.setattr(blender3d, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(blender3d, "chains", lambda dirs=None, alive=None: [
        dict(blender3d.chain_state(x), profile=p, dir=x, alive=True) for p, x in [("p", first), ("q", second)]])
    assert [c["dir"] for c in blender3d._earlier_chains(second)] == [first]
    assert blender3d._earlier_chains(first) == []


def test_crash_guard_stops_a_chunk_before_the_gpu_gives_out():
    normal = [1.7, 1.8, 1.9, 2.0, 2.2, 2.5, 3.0, 3.5, 4.0, 4.5] + [6.0, 7.0, 7.5]   # the usual heat throttling
    assert blender3d._throttled(normal, 82) == ""
    failing = normal[:10] + [22.0, 26.0, 27.7]                                     # the night of 2026-12-18
    assert "slowed to 26 s" in blender3d._throttled(failing, 82)
    assert blender3d._throttled([2.0] * 3, 88) == "GPU 88 C"
    assert blender3d._throttled([2.0] * 5 + [30.0], 70) == ""                       # too few frames to judge


def test_paused_chains_wait_for_their_condition(tmp_path, monkeypatch):
    kitchen, solar = _film(tmp_path / "a"), _film(tmp_path / "b")
    kitchen = kitchen.rename(tmp_path / "a" / "kitchen-v2")
    _chain_log(kitchen, "2026-12-18T17:05:36 chain started (pid 1)", "2026-12-18T17:20:00 paused by hand (until driver != 616.92)")
    _chain_log(solar, "2026-12-18T16:09:48 chain started (pid 2)", "2026-12-18T17:20:00 paused by hand (until after kitchen-v2)")
    dirs = [("p", kitchen), ("q", solar)]
    assert blender3d.chain_state(kitchen)["until"] == "driver != 616.92"
    monkeypatch.setattr(blender3d, "_driver", lambda: "616.92")
    out, started, _ = _watch(monkeypatch, dirs, alive=lambda pid: False)
    assert started == []                                           # same driver: both stay paused
    monkeypatch.setattr(blender3d, "_driver", lambda: "620.10")
    out, started, alerts = _watch(monkeypatch, dirs, alive=lambda pid: False)
    assert started == [("p", kitchen)] and "driver != 616.92" in alerts[0][0]   # the solar film waits for kitchen
    with open(kitchen / "work" / "chain.log", "a", encoding="utf-8") as fh:
        fh.write("2026-12-18T20:00:00 chain started (pid 3)\n2026-12-19T04:00:00 sent to the review group\n")
    out, started, _ = _watch(monkeypatch, dirs, alive=lambda pid: False)
    assert started == [("q", solar)]


def test_pause_kills_the_chain_and_logs(tmp_path, monkeypatch):
    d = _film(tmp_path)
    _chain_log(d, "2026-12-18T17:05:36 chain started (pid 28160)")
    monkeypatch.setattr(blender3d, "_pid_alive", lambda pid: True)
    killed = []
    assert "until driver != 616.92" in blender3d.pause(d, "driver != 616.92", kill=killed.append)
    assert killed == [28160] and blender3d.chain_state(d)["state"] == "paused"


def test_gpu_temp_reads_decimal_driver_output(monkeypatch):
    # newer NVIDIA drivers print "60.19"; reading None switched the cool-down and the 87 C stop off
    import subprocess
    monkeypatch.setattr(blender3d.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="86.6\n", stderr=""))
    assert blender3d._gpu_temp() == 87
