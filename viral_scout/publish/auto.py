"""The posting job: `python -m viral_scout publish <profile> autopost [--dry-run]` (task "viral-scout <p>.autopost",
every 30 min). No Claude: it only posts what the film and posts jobs queued, through the official APIs.

Films (ready-to-post.md): a row whose date is today (or up to publish.late_days back, when the PC was off) and whose
time came (the n-th row of a date posts at publish.times[n]) goes to every platform with auto_post: true, if it is
approved (✅, or `✅ auto` when publish.approval is auto) and not stopped (🛑). Caption: caption.md in the film folder.
Text/photo posts (Social/post-queue.md): the same, at publish.posts.times, to publish.posts.platforms.
Each platform posts once (published.jsonl); when every auto platform is done the row becomes `📤 posted <date>`.
At most publish.max_per_run (default 1) films and posts go out per run, so a backlog is spread over the ticks.
Platforms in publish.by_hand (e.g. [linkedin]) are never posted through the API: when a film or post is due, its media
and that platform's own text go to the business's bot once, and the owner posts them by hand (docs/linkedin.md).
Then the comment challenges: see replies.py.
"""
import json
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .. import config
from ..jobs.state import Lock
from . import cli as pcli
from . import connect, core, threads, tiktok

NODE = Path(__file__).resolve().parent / "node"


def data_dir(cfg):
    d = config.ROOT / "data" / "publish" / cfg["name"]
    d.mkdir(parents=True, exist_ok=True)
    return d


def published(cfg):
    """[(platform, key)] already posted: key = the video file name or the post file name."""
    f = data_dir(cfg) / "published.jsonl"
    out = set()
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            out.add((r.get("platform"), r.get("video") or r.get("post")))
    return out


def last_posted(cfg):
    """{platform: date of its latest post} from published.jsonl (UTC date of the log time)."""
    f = data_dir(cfg) / "published.jsonl"
    out = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                d = date.fromisoformat(str(r.get("time", ""))[:10])
            except ValueError:
                continue
            if r.get("platform") and d > out.get(r["platform"], date.min):
                out[r["platform"]] = d
    return out


def resting(ps, cfg, now):
    """Platforms whose posts.every_days pace says not today (e.g. {linkedin: 3}: one post every 3 days)."""
    every = ps.get("every_days") or {}
    last = last_posted(cfg)
    return {p for p, n in every.items() if p in last and (now.date() - last[p]).days < int(n or 1)}


def set_status(path, match, status):
    """Replace the last cell of the queue line that contains `match` (the mp4 or post file path)."""
    p = Path(path)
    lines = p.read_text(encoding="utf-8").split("\n")
    for i, line in enumerate(lines):
        if re.match(r"^\|\s*\d{4}-\d{2}-\d{2}\s*\|", line) and match in line:
            cells = line.rstrip().rstrip("|").split("|")
            cells[-1] = f" {status} "
            lines[i] = "|".join(cells) + "|"
            break
    p.write_text("\n".join(lines), encoding="utf-8")


def films_posted_on(cfg, s, day):
    """Video file names posted through the API on `day` (the profile's local date): the per_day cap counts these."""
    f = data_dir(cfg) / "published.jsonl"
    out = set()
    if not f.exists():
        return out
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(s["timezone"])
    except Exception:
        tz = None
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            t = datetime.fromisoformat(r["time"].replace("Z", "+00:00"))
        except (ValueError, KeyError, TypeError):
            continue
        if not r.get("video") or r.get("mode") == "by_hand":
            continue
        if t.tzinfo:   # no tz database on the PC (no tzdata): the PC's own zone, which is what core.now_in falls back to
            t = t.astimezone(tz) if tz else t.astimezone()
        if t.date() == day:
            out.add(r["video"])
    return out


def paused(s, now):
    """The break date when publish.pause_until is still ahead, else ''."""
    p = str(s.get("pause_until") or "")
    try:
        return p if p and now.date() < date.fromisoformat(p) else ""
    except ValueError:
        return ""


def due(s, rows, row, now, times, late_days):
    """None when the row should post now, else why not."""
    try:
        d = date.fromisoformat(row["date"])
    except ValueError:
        return "bad date"
    today = now.date()
    if core.posted(row):
        return "posted"
    if core.stopped(row):
        return "stopped"
    if d > today:
        return "later"
    if d < today - timedelta(days=late_days):
        return "missed"
    t = core.post_time(s, rows, row, times)
    if d == today and now.strftime("%H:%M") < t:
        return f"at {t}"
    if not core.approved(row) and s["approval"] != "auto":       # auto: every queued row that is not 🛑 counts
        return "waiting for approval"
    return None


def caption_for(video):
    v = Path(video)
    film = v.parent.parent if v.parent.name == "out" else v.parent
    return next((f for f in (film / "caption.md", v.with_suffix(".caption.md")) if f.exists()), None)


def _node(cmd, cfg, dry):
    if dry:
        return 0, "dry run: " + " ".join(cmd[:4]) + " …"
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=pcli.node_env(cfg), cwd=str(NODE))
    return p.returncode, (p.stdout + p.stderr).strip()


def _remember_challenge(cfg, cap, key, before):
    """After a post: every new published.jsonl line for `key` gets the caption's challenge (replies.py reads it)."""
    if not (cap.get("challenge") or cap.get("mentions")):
        return
    f = data_dir(cfg) / "published.jsonl"
    if not f.exists():              # every platform failed: nothing was posted, so nothing to watch
        return
    out = data_dir(cfg) / "challenges.jsonl"
    with out.open("a", encoding="utf-8") as fh:
        for line in f.read_text(encoding="utf-8").splitlines()[before:]:
            r = json.loads(line)
            if (r.get("video") or r.get("post")) == key:
                fh.write(json.dumps({**r, "challenge": cap.get("challenge", ""), "mentions": cap.get("mentions", 0),
                                     "reward": cap.get("reward", "")}, ensure_ascii=False) + "\n")


def log_published(cfg, platform, pid, key, **extra):
    f = data_dir(cfg) / "published.jsonl"
    with f.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "platform": platform, "id": pid,
                             "video": key, **extra}, ensure_ascii=False) + "\n")


def _tiktok(cfg, row, video, cap, dry):
    """The film → the business's TikTok inbox as a draft, and its TikTok caption to the owner's bot."""
    if dry:
        return "dry run: tiktok draft"
    r = tiktok.upload_draft(cfg, video)
    text = core.parse_caption(cap.read_text(encoding="utf-8"))["tiktok"]
    log_published(cfg, "tiktok", r["id"], video.name, mode="draft", caption=text[:2200])
    return tiktok.tell_owner(cfg, row["title"], text)


def film_link(cfg, video_name, s):
    """Where the film can be watched: its Instagram Reel, else its YouTube Short, else the site's link."""
    f = data_dir(cfg) / "published.jsonl"
    rows = []
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    for want in ("instagram", "youtube"):
        r = next((x for x in reversed(rows) if x.get("platform") == want and x.get("video") == video_name and x.get("permalink")), None)
        if r:
            return r["permalink"]
    return core.utm_link(s["link"], "threads", Path(video_name).stem, s)


def _threads(cfg, text, link, key, field, dry):
    if dry:
        return "dry run: threads post"
    r = threads.post(cfg, text, link)
    with (data_dir(cfg) / "published.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "platform": "threads",
                             "id": r["id"], "permalink": r["link"], field: key}, ensure_ascii=False) + "\n")
    return r["link"] or r["id"]


def by_hand(s):
    """Platforms the owner posts by hand from the bot (publish.by_hand); never auto-posted."""
    return [str(p).lower() for p in s.get("by_hand") or []]


def _hand_targets(s, cap, done, key, plats):
    """by_hand platforms this film/post goes to and that weren't sent yet. LinkedIn (OWN_SECTION_ONLY) needs its own
    ## section; other platforms need to be in `plats` (the film or posts platforms) or have their own section."""
    out = []
    for p in by_hand(s):
        if (p, key) in done:
            continue
        if p in cap["sections"] or (p not in core.OWN_SECTION_ONLY and p in plats):
            out.append(p)
    return out


def _send_by_hand(cfg, platform, title, text, media, key, field, dry, client=None):
    """The media (film or photo) with a short label, then the platform's text alone so it copies cleanly."""
    if dry:
        return f"dry run: {platform} text{' + ' + Path(media).name if media else ''} to the bot"
    from .. import notes
    c = client or notes.client(cfg)
    label = f"✋ {platform.capitalize()}: post by hand · {title}\nThe text to copy is the next message."
    if media:
        c.send(str(media), label, tags=f"{platform} byhand")
    else:
        c.send_text(label)
    c.send_text(text.strip())
    with (data_dir(cfg) / "published.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "platform": platform,
                             "id": "", "mode": "by_hand", field: key}, ensure_ascii=False) + "\n")
    return "sent to the bot"


def _hand(cfg, s, row, cap, done, key, field, plats, media, dry, client):
    out = []
    for p in _hand_targets(s, cap, done, key, plats):
        try:
            text = cap.get(p) or ""
            if field == "film" and cap["ai"] and not re.search(r"\bAI\b", text):   # no API label by hand: say it plainly
                text = text.rstrip() + "\n\nAI voice."
            out.append(f"{field} {row['title']} → {p} (by hand): {_send_by_hand(cfg, p, row['title'], text, media, key, field, dry, client)}")
        except Exception as e:
            out.append(f"{field} {row['title']} → {p} (by hand): failed to send to the bot: {str(e)[:300]}")
    return out


def _count(cfg):
    f = data_dir(cfg) / "published.jsonl"
    return len(f.read_text(encoding="utf-8").splitlines()) if f.exists() else 0


def films(cfg, now, dry=False, run_node=None, hand_client=None):
    s = core.settings(cfg)
    auto = [p for p in s["platforms"] if core.auto_post(s, p) and p not in by_hand(s)]
    out = []
    if not auto and not by_hand(s):
        return out
    rows = core.read_queue(s["queue"])
    done = published(cfg)
    cap_n, sent = int(s.get("max_per_run", 1)), 0   # catch-up after the PC was off: one film per tick, not a burst
    today = films_posted_on(cfg, s, now.date())     # publish.per_day is a hard cap per calendar day, catch-up included
    for row in rows:
        why = due(s, rows, row, now, s["times"], int(s.get("late_days", 1)))
        if not why and sent >= cap_n:
            out.append(f"film {row['date']} {row['title']}: next run (max_per_run {cap_n})")
            continue
        if not why and Path(row["video"]).name not in today and len(today) >= max(1, int(s["per_day"])):
            out.append(f"film {row['date']} {row['title']}: tomorrow (publish.per_day {s['per_day']} already posted today)")
            continue
        if why:
            if why == "waiting for approval":
                out.append(f"film {row['date']} {row['title']}: {why}")
            elif why == "missed" and row["date"] == str(now.date() - timedelta(days=int(s.get("late_days", 1)) + 1)):
                out.append(f"film {row['date']} {row['title']}: missed, never posted (PC off, or it kept failing)")
            continue
        video = Path(row["video"])
        cap = caption_for(video) if row["video"] else None
        if not video.exists() or not cap:
            out.append(f"film {row['date']} {row['title']}: {'video not found' if not video.exists() else 'no caption.md in the film folder'}")
            continue
        out += _hand(cfg, s, row, core.parse_caption(cap.read_text(encoding="utf-8")), done, video.name, "film",
                     s["platforms"], video, dry, hand_client)
        todo = [p for p in auto if (p, video.name) not in done]
        if todo:
            pp = pcli.post_plan(cfg, video, cap.read_text(encoding="utf-8"), todo)
            if pp["problems"]:
                out.append(f"film {row['title']}: caption problems: {'; '.join(pp['problems'])}")
                continue
            if not pp["auto"]:
                out.append(f"film {row['title']}: keys missing for {', '.join(pp['missing'])}")
                continue
            sent += 1
            today.add(video.name)
            if "tiktok" in pp["auto"]:
                try:
                    out.append(f"film {row['title']} → tiktok draft: {_tiktok(cfg, row, video, cap, dry)}")
                except Exception as e:  # TikTok down must not stop the other platforms
                    out.append(f"film {row['title']} → tiktok: {str(e)[:300]}")
                pp["auto"] = [p for p in pp["auto"] if p != "tiktok"]
            want_threads = "threads" in pp["auto"]
            pp["auto"] = [p for p in pp["auto"] if p != "threads"]
            if pp["auto"]:
                args = type("A", (), {"dry_run": dry, "at": None, "video_url": None, "cover_url": None, "cover": None})()
                before = _count(cfg)
                code, log = (run_node or _node)(pcli.node_command(cfg, pp, cap, args), cfg, dry)
                if not dry:
                    _remember_challenge(cfg, core.parse_caption(cap.read_text(encoding="utf-8")), video.name, before)
                out.append(f"film {row['title']} → {', '.join(pp['auto'])}: exit {code}" + (f"\n{log[-600:]}" if code else ""))
            if want_threads:              # after the others, so it can link to the Reel / Short
                try:
                    c = core.parse_caption(cap.read_text(encoding="utf-8"))
                    text = c["threads"]
                    if c["ai"] and not re.search(r"\bAI\b", text):   # Threads has no API AI label: say it plainly
                        text = text.rstrip() + "\n\nAI voice."
                    out.append(f"film {row['title']} → threads: {_threads(cfg, text, film_link(cfg, video.name, s), video.name, 'video', dry)}")
                except Exception as e:
                    out.append(f"film {row['title']} → threads: {str(e)[:300]}")
            done = published(cfg)
        left = [p for p in auto if (p, video.name) not in done]
        if auto and not left and not dry:
            set_status(s["queue"], row["video"], f"📤 posted {now:%Y-%m-%d} (auto)")
        elif left and not todo:
            out.append(f"film {row['title']}: still not on {', '.join(left)}")
    return out


def posts(cfg, now, dry=False, run_node=None, hand_client=None):
    s = core.settings(cfg)
    ps = s["posts"]
    plats = [p for p in ps.get("platforms") or [] if p in ("facebook", "linkedin", "threads") and core.auto_post(s, p)
             and p not in by_hand(s)]
    out = []
    if not ps.get("enabled") or not (plats or by_hand(s)):
        return out
    rows = core.read_posts(s["posts_queue"])
    done = published(cfg)
    cap_n, sent = int(s.get("max_per_run", 1)), 0
    for row in rows:
        why = due(s, rows, row, now, ps.get("times") or ["10:00"], int(s.get("late_days", 1)))
        if not why and sent >= cap_n:
            out.append(f"post {row['date']} {row['title']}: next run (max_per_run {cap_n})")
            continue
        if why:
            if why == "waiting for approval":
                out.append(f"post {row['date']} {row['title']}: {why}")
            continue
        f = Path(row["file"])
        if not f.exists():
            out.append(f"post {row['title']}: file not found {f}")
            continue
        cap = core.parse_caption(f.read_text(encoding="utf-8"))
        photo = None
        if cap["photo"]:
            photo = Path(cap["photo"]) if Path(cap["photo"]).is_absolute() else f.parent / cap["photo"]
        out += _hand(cfg, s, row, cap, done, f.name, "post", ps.get("platforms") or [],
                     photo if photo and photo.exists() else None, dry, hand_client)
        rest = resting(ps, cfg, now)          # posts.every_days: this post skips a resting platform for good
        own = [p for p in plats if p in core.OWN_SECTION_ONLY and p not in cap["sections"]]
        if own:
            out.append(f"post {row['title']}: skips {', '.join(own)} (no own ## section in the post)")
        want = [p for p in plats if p not in rest and p not in own]
        todo = [p for p in want if (p, f.name) not in done]
        if rest & set(plats) and todo:
            out.append(f"post {row['title']}: skips {', '.join(sorted(rest & set(plats)))} (posts.every_days)")
        if todo:
            sent += 1
        if "threads" in todo:             # text only: Threads takes photos from a public URL alone
            try:
                out.append(f"post {row['title']} → threads: {_threads(cfg, cap['threads'], '', f.name, 'post', dry)}")
            except Exception as e:
                out.append(f"post {row['title']} → threads: {str(e)[:300]}")
            todo = [p for p in todo if p != "threads"]
        if todo:
            cmd = ["node", str(NODE / "post.mjs"), "--caption-file", str(f), "--only", ",".join(todo),
                   "--log", str(data_dir(cfg) / "published.jsonl")]
            if photo:
                cmd += ["--photo", str(photo)]
            if dry:
                cmd.append("--dry-run")
            before = _count(cfg)
            code, log = (run_node or _node)(cmd, cfg, dry)
            if not dry:
                _remember_challenge(cfg, cap, f.name, before)
            out.append(f"post {row['title']} → {', '.join(todo)}: exit {code}" + (f"\n{log[-600:]}" if code else ""))
            done = published(cfg)
        if plats and not [p for p in want if (p, f.name) not in done] and not dry:
            set_status(s["posts_queue"], row["file"], f"📤 posted {now:%Y-%m-%d} (auto)")
    return out


def _fresh_posts(cfg, now, days=3):
    """Something went out in the last `days` days (published.jsonl): its numbers are still moving."""
    f = data_dir(cfg) / "published.jsonl"
    if not f.exists():
        return False
    cut = (now - timedelta(days=days)).strftime("%Y-%m-%d")
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            if (json.loads(line).get("time") or "")[:10] >= cut:
                return True
        except ValueError:
            continue
    return False


def measure(cfg, now, build=None):
    """Once a day (from 07:00): pull the business's own post numbers (perf), so the idea and film jobs can read what
    worked. Again from 19:00 while something posted in the last 3 days is still settling: a reel pulled hours after
    posting is still being shown to people, and the evening pull catches its numbers up.
    Only with the business's own keys; a failure is a log line, never an alert storm."""
    from ..perf import run as perf
    if now.hour < 7 or not perf.own_keys(cfg):
        return []
    marker = data_dir(cfg) / f"perf-{now:%Y-%m-%d}.done"
    if marker.exists():
        marker = data_dir(cfg) / f"perf-{now:%Y-%m-%d}-evening.done"
        if marker.exists() or now.hour < 19 or not _fresh_posts(cfg, now):
            return []
    marker.write_text(now.isoformat(timespec="seconds"), encoding="utf-8")
    try:
        data, (md, _) = (build or perf.build)(cfg, True, True)
        n = len(data.get("records") or [])
        errs = (data.get("sources") or {}).get("errors") or []
        return [f"perf: {n} of your own posts measured → {md}"] + [f"perf note: {e}"[:300] for e in errs[:2]]
    except Exception as e:
        return [f"perf note: measuring failed ({str(e)[:200]})"]


def short_day(cfg, s, now):
    """Fewer films queued for today than publish.per_day, once the first posting time has passed: the film job is behind."""
    if not any(core.auto_post(s, p) for p in s["platforms"]):
        return []
    first = (s["times"] or ["18:30"])[0]
    if now.strftime("%H:%M") < first:
        return []
    rows = core.read_queue(s["queue"])
    gap = max(1, int(s.get("every_days") or 1), int(s.get("alert_after_days") or 1))
    if gap > 1:  # behind only when no film was queued on any of the last N days (every_days, or alert_after_days when an
        # empty day is allowed: the film job skips a day rather than queue a film below the bar)
        days = {str(now.date() - timedelta(days=i)) for i in range(gap)}
        if any(r["date"] in days for r in rows):
            return []
        return [f"no film queued in the last {gap} days: the film job is behind (check its log)"]
    n = len([r for r in rows if r["date"] == str(now.date())])
    want = max(1, int(s["per_day"]))
    return [f"only {n} of {want} films queued for today {now:%Y-%m-%d}: the film job is behind (check its log)"] if n < want else []


def run(cfg, now=None, dry=False, run_node=None, replier=None, alert=None):
    s = core.settings(cfg)
    now = now or core.now_in(s["timezone"])
    now = now.replace(tzinfo=None) if isinstance(now, datetime) else now
    lock = Lock(data_dir(cfg) / "autopost.lock", 2, f"{cfg['name']}:autopost")
    if not dry and not lock.acquire():
        return "busy: another autopost run is posting"
    try:
        brk = paused(s, now)
        if brk:   # publish.pause_until: a break the owner asked for; nothing posts, the rest (measure, alerts) runs
            out = [f"paused: nothing posts before {brk} (publish.pause_until)"]
        else:
            out = films(cfg, now, dry, run_node) + posts(cfg, now, dry, run_node) + short_day(cfg, s, now)
        if not dry:
            out += measure(cfg, now)
        if s["challenges"].get("enabled"):
            from . import replies
            out += (replier or replies.run)(cfg, dry=dry)
        out += connect.expiring(cfg, now.date())
        if not dry:
            from . import notify
            bad = notify.problems(out)
            if bad:
                how = (alert or notify.alert)(cfg, "posting problem", bad, now)
                if how:
                    out.append(f"alert sent ({how})")
        return "\n".join(out) or "nothing due"
    finally:
        lock.release()
