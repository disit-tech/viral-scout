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
    assert "--from" in calls[0] and calls[0][calls[0].index("--from") + 1] == "8"   # resumes after the last frame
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
