"""The Activity page's "This PC" block: process labels, film render progress from send.log, task times."""
import os
import time

import pytest

from viral_scout import machine
from viral_scout.video import blender3d


@pytest.fixture(autouse=True)
def _no_real_pc(monkeypatch):
    """Only the test's films and crashes: not the real profiles' films_dir or this PC's event log."""
    monkeypatch.setattr(blender3d, "film_dirs", lambda: [])
    monkeypatch.setattr(machine, "pc_crashes", lambda days=7: [])


def test_labels_for_heavy_processes():
    k, w = machine._label("blender.exe", '"C:\\B\\blender.exe" -b -P scene_full.py -- out/full --from 824 --to 831')
    assert k == "render" and "824-831" in w
    assert machine._label("blender.exe", "blender.exe")[0] == "app"
    k, w = machine._label("python.exe", "python.exe -m viral_scout.video.voice ref.wav D:\\x\\films\\away-heat-55\\voice.wav t.txt")
    assert k == "voice" and "away-heat-55" in w
    k, w = machine._label("powershell.exe", "powershell.exe -NoProfile -File D:\\v\\films\\kitchen\\render_and_send.ps1")
    assert k == "script" and "render_and_send.ps1 (kitchen)" == w
    assert machine._label("powershell.exe", "powershell.exe -File D:\\r\\scripts\\tasks.ps1 list") is None
    assert machine._label("python.exe", "python.exe -m viral_scout activity") is None
    assert machine._label("node.exe", "node.exe server.js") is None


def test_task_scheduler_times():
    assert machine._iso("2026-12-14T21:00:00.1234567-06:00").microsecond == 123456
    assert machine._iso(None) is None


def _film(tmp_path, lines, frames, total=100):
    film = tmp_path / "data" / "video" / "biz" / "films" / "f1"
    (film / "work").mkdir(parents=True)
    (film / "out" / "full").mkdir(parents=True)
    (film / "render_and_send.ps1").write_text(f"$total = {total}\n", encoding="utf-8")
    for i in range(1, frames + 1):
        (film / "out" / "full" / f"f_{i:04d}.png").write_bytes(b"")
    (film / "work" / "send.log").write_text("\ufeff" + "\n".join(lines) + "\n", encoding="utf-8")
    return film


def test_render_progress_and_states(tmp_path, monkeypatch):
    monkeypatch.setattr(machine.config, "ROOT", tmp_path)
    film = _film(tmp_path, ["2026-12-14T20:00:00 render 1-30 (GPU 77 C)", "2026-12-14T20:10:00 render 31-60 (GPU 79 C)"], 45)
    procs = [{"pid": 5, "name": "powershell.exe", "kind": "script", "what": "", "cmd": f"-File {film}\\render_and_send.ps1"}]
    r = machine.renders(procs=procs)[0]
    assert (r["state"], r["frames_done"], r["frames_total"]) == ("waiting", 45, 100)
    assert r["sec_per_frame"] == 20.0 and r["eta_local"]
    assert [c["gpu_c"] for c in r["chunks"]] == [77, 79]
    procs.append({"pid": 6, "name": "blender.exe", "kind": "render", "what": "", "cmd": "blender -b -P scene_full.py"})
    assert machine.renders(procs=procs)[0]["state"] == "rendering"
    # no process: recent log → finishing; old log → stopped; a last line saying sent/done → done
    assert machine.renders(procs=[])[0]["state"] == "finishing"
    log = film / "work" / "send.log"
    old = time.time() - 3600
    os.utime(log, (old, old))
    assert machine.renders(procs=[])[0]["state"] == "stopped"
    log.write_text("2026-12-14T21:06:58 render done, 100 frames\nsent: message 596, 14.7 MB\n", encoding="utf-8")
    assert machine.renders(procs=[])[0]["state"] == "done"
    log.write_text("2026-12-14T21:07:21 FAILED: blender exit 1\n", encoding="utf-8")
    assert machine.renders(procs=[])[0]["state"] == "failed"


def test_render_total_ignores_stale_shorter_script(tmp_path, monkeypatch):
    # an old script from a shorter cut sorts first; the film's length is the largest total
    monkeypatch.setattr(machine.config, "ROOT", tmp_path)
    film = _film(tmp_path, ["2026-12-14T21:06:58 render done", "sent: message 596, 14.7 MB"], 120, total=50)
    (film / "resume_and_send.ps1").write_text("$total = 120\n", encoding="utf-8")
    r = machine.renders(procs=[])[0]
    assert (r["frames_done"], r["frames_total"]) == (120, 120)


CRASHES = [{"at": "2026-12-18T18:51:46", "back": "2026-12-18T22:37:45", "code": "0x113", "cause": "graphics driver crash"},
           {"at": "2026-12-18T00:23:36", "back": "2026-12-18T15:31:26", "code": "0x113", "cause": "graphics driver crash"}]


def test_windows_crash_events_pair_reboot_code_and_time():
    ev = [{"id": 41, "t": "2026-12-18T22:37:45", "p": ["275", "0"]},
          {"id": 6008, "t": "2026-12-18T22:38:02", "p": ["6:51:46 PM", "\u200e12/\u200e18/\u200e2026"]},
          {"id": 41, "t": "2026-12-17T09:00:00", "p": ["0", "0"]}]
    c = machine._parse_crashes(ev)
    assert c[0] == {"at": "2026-12-18T18:51:46", "back": "2026-12-18T22:37:45", "code": "0x113",
                    "cause": "graphics driver crash (blue screen 0x113)"}
    assert c[1]["at"] is None and "froze or lost power" in c[1]["cause"]


def test_chain_crashes_found_resumed_and_open():
    lines = ["2026-12-17T23:05:43 chain started (pid 4356)",
             "2026-12-18T00:18:15 render 501-1000 of 5544 (eevee), GPU 79 C",
             "2026-12-18T17:05:36 watchdog: chain pid 4356 gone at 601 frames (PC crash, restart or shutdown); resuming",
             "2026-12-18T17:05:36 chain started (pid 28160)",
             "2026-12-18T18:52:42 render 940-1439 of 5544 (eevee), GPU None C",   # 6008's time is before this line
             "2026-12-18T22:40:13 paused by hand",
             "2026-12-18T22:43:27 chain started (pid 25232)"]
    c = machine._chain_crashes(lines, CRASHES, alive=True)
    assert [(x["at"], x["frames"], x["resumed"]) for x in c] == [
        ("2026-12-18T00:23:36", 601, "2026-12-18T17:05:36"), ("2026-12-18T18:51:46", None, "2026-12-18T22:43:27")]
    # the chain is dead right now: the last crash is open (not resumed yet)
    c = machine._chain_crashes(lines[:5], CRASHES, alive=False)
    assert c[-1]["at"] == "2026-12-18T18:51:46" and c[-1]["resumed"] is None
    # a paused chain doesn't "crash" when the PC goes down
    assert machine._chain_crashes(["2026-12-18T17:00:00 chain started (pid 1)", "2026-12-18T17:10:00 paused by hand",
                                   "2026-12-18T23:00:00 chain started (pid 2)"], CRASHES) == []


def test_chain_film_shows_crashed_state(tmp_path, monkeypatch):
    monkeypatch.setattr(machine.config, "ROOT", tmp_path)
    monkeypatch.setattr(machine, "pc_crashes", lambda days=7: CRASHES)
    monkeypatch.setattr(blender3d, "_pid_alive", lambda pid: False)
    film = _film(tmp_path, [], 940)
    (film / "work" / "send.log").unlink()
    (film / "work" / "chain.log").write_text("2026-12-18T17:05:36 chain started (pid 28160)\n"
                                            "2026-12-18T18:52:42 render 940-1439 of 5544 (eevee), GPU None C\n", encoding="utf-8")
    os.utime(film / "work" / "chain.log")
    r = machine.renders(procs=[], hours=10 ** 6)[0]
    assert (r["state"], r["frames_done"], r["frames_total"]) == ("crashed", 940, 5544)
    assert r["crashes"][-1]["at"] == "2026-12-18T18:51:46" and r["crashes"][-1]["frames"] == 940
