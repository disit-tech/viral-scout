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
