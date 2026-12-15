"""viral-scout CLI.

  python -m viral_scout run <profile> [--no-recheck] [--no-discover] [--quiet]
  python -m viral_scout ads <profile> [--quiet]               best-performing ads in the niche → ads report
  python -m viral_scout add <profile> <url> [<url> ...]      track posts (e.g. reels someone sent you)
  python -m viral_scout save <profile> <id|url> ... [--note]  save to the Obsidian swipe file
  python -m viral_scout dismiss <profile> <id|url> ...        hide from future reports
  python -m viral_scout status <profile> <note.md> <status>   move a swipe note
  python -m viral_scout export [profiles]                     data for the dashboard
  python -m viral_scout search "<query>" [--profile p]        search everything collected
  python -m viral_scout new <name> --business ... --keywords "a; b" [--research] [--run]
  python -m viral_scout competitors <profile> ["query"] [--near "City, ST"]
  python -m viral_scout keys [status | test [NAME] | set NAME [VALUE|-]]
  python -m viral_scout keys connect meta|google|tiktok   one sign-in per platform fills its keys (docs/setup.md)
  python -m viral_scout perf <profile> [--no-pull]               own performance (your videos and ads) → report
  python -m viral_scout perf import <profile> <file.csv> --source meta|tiktok|youtube|generic
  python -m viral_scout perf auth youtube                         OAuth for the YouTube Analytics API
  python -m viral_scout ideas <profile> info | pull | push <file> | tracked <ids> | pack <id> <note.md> ...  (docs/ideas.md)
  python -m viral_scout profiles
  python -m viral_scout profile <name> get | set                 editable fields as JSON / apply JSON from stdin
  python -m viral_scout publish <profile> plan | today | post <file> --caption <c.md> [--dry-run]   (docs/publish-and-jobs.md)
  python -m viral_scout jobs <profile> run <job> | list | prompt <job> | install-plan             unattended studio jobs
  python -m viral_scout notes <profile> [list | pending | done|skip|reply <id> "text" | send <file> "caption"]
  python -m viral_scout telemetry [status | show | on | off | profiles on|off | changes on|off]   opt-in usage stats (docs/telemetry.md)
  python -m viral_scout storage [json | set <field> <value> | pull-stats | backup | restore <file>]   (docs/storage.md)
  python -m viral_scout video [<profile>] doctor|cut|make|cards|render|voice|film|still   video generation (docs/video.md)
"""
import argparse
import sys

from . import config


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    config.load_env()
    argv = sys.argv[1:] if argv is None else argv
    from . import telemetry   # opt-in only: one event per command when the user said yes (docs/telemetry.md)
    return telemetry.wrap(argv, lambda: _main(argv))


def _main(argv):
    if argv and argv[0] == "telemetry":
        from .telemetry import cli as telemetry_cli
        return telemetry_cli(argv[1:])
    if argv and argv[0] == "storage":              # Markdown copy of usage stats, backups of data/ (docs/storage.md)
        from .storage import cli as storage_cli
        return storage_cli(argv[1:])
    if argv and argv[0] == "setup-check":          # what still needs setting up, per feature (dashboard checklists)
        from .setup_check import cli as setup_cli
        return setup_cli(argv[1:])
    if argv and argv[0] == "activity":             # live jobs + Apify runs (the dashboard's Activity page)
        from .activity import cli as activity_cli
        return activity_cli(argv[1:])
    if argv and argv[0] == "demand":               # search demand (Google Trends via Apify)
        if len(argv) < 2:
            print("usage: python -m viral_scout demand <profile> [--force] [--quiet]")
            return 2
        from . import activity, demand
        cfg = config.load(argv[1])
        from pathlib import Path as _P
        sf = _P(argv[argv.index("--status-file") + 1]) if "--status-file" in argv[:-1] else None

        def status(**kw):                          # dashboard jobs (api/run): running / done / failed
            if sf:
                import json as _json
                from datetime import datetime as _dt
                sf.parent.mkdir(parents=True, exist_ok=True)
                sf.write_text(_json.dumps({"profile": cfg["name"], "updated": _dt.now().isoformat(), **kw}), encoding="utf-8")
        status(status="running")
        try:
            with activity.track(cfg["name"], "demand", argv):
                code = demand.cli(cfg, force="--force" in argv, quiet="--quiet" in argv)
        except Exception as err:
            status(status="failed", error=str(err)[:500])
            raise
        status(status="done" if not code else "failed", **({} if not code else {"error": f"exit {code}"}))
        return code
    if argv and argv[0] in ("publish", "jobs", "notes"):   # studio: publishing, unattended jobs, owner notes
        if argv[0] == "notes":
            from .notes import cli as notes_cli
            return notes_cli(argv[1:])
        if argv[0] == "jobs":
            from .jobs.cli import main as jobs_main
            return jobs_main(argv[1:])
        from .publish.cli import main as publish_main
        return publish_main(argv[1:])
    if argv and argv[0] == "profile":              # edit a profile without losing its comments (dashboard Settings)
        from .profile_edit import cli as profile_cli
        return profile_cli(argv[1:])
    if argv and argv[0] == "ad":                   # one ad: transcribe | analyze | save
        if len(argv) < 4 or argv[3] not in ("transcribe", "analyze", "save"):
            print("usage: python -m viral_scout ad <profile> <ad key> transcribe|analyze|save [--force]")
            return 2
        from . import activity
        from .ads import extra
        cfg = config.load(argv[1])
        with activity.track(cfg["name"], f"ad {argv[3]}", argv):
            return extra.cli(cfg, argv[2], argv[3], force="--force" in argv)
    if argv and argv[0] == "breakdown":           # Gemini watches one post (visual hook, on-screen text, cuts)
        if len(argv) < 3:
            print("usage: python -m viral_scout breakdown <profile> <post id | URL> [--force]")
            return 2
        from . import activity, breakdown
        cfg = config.load(argv[1])
        with activity.track(cfg["name"], "breakdown", argv):
            return breakdown.cli(cfg, argv[2], force="--force" in argv)
    if argv[:2] == ["score", "run"]:              # one post scored by Claude headless (dashboard button)
        if len(argv) < 4:
            print("usage: python -m viral_scout score run <profile> <post_id> [--force]")
            return 2
        from . import activity, score_ai
        cfg = config.load(argv[2])
        with activity.track(cfg["name"], "score", argv):
            try:
                score_ai.run(cfg, argv[3], force="--force" in argv)
            except (ValueError, RuntimeError) as err:
                print(f"ERROR: {err}")
                return 1
        return 0
    if argv and argv[0] == "ideas":                # ideas API: pull ratings, push batches, content packs
        from .ideas import main as ideas_main
        return ideas_main(argv[1:])
    if argv and argv[0] == "paid":                 # own ad accounts: pull, cap check, pause/resume/budget, log
        from . import activity
        from .paid.cli import main as paid_main
        if len(argv) > 2 and argv[1] != "auth" and argv[2] in ("pause", "resume", "budget", "ask", "enforce"):
            with activity.track(argv[1], f"paid {argv[2]}", argv):
                return paid_main(argv[1:])
        return paid_main(argv[1:])
    if argv[:1] == ["keys"] and (argv[1:2] in (["meta"], ["google"], ["tiktok"]) or argv[1:2] == ["connect"]):
        # the sign-ins have their own flags
        from . import keys
        return keys.cli(argv[1:])
    if argv and argv[0] == "perf":                 # own performance has its own sub-commands
        from .perf.cli import main as perf_main
        if len(argv) > 1 and not argv[1].startswith("-") and argv[1] not in ("import", "auth"):
            from . import activity
            with activity.track(argv[1], "perf", argv):
                return perf_main(argv[1:])
        return perf_main(argv[1:])
    from . import run   # after load_env, so VIRAL_SCOUT_YTDLP from .env applies
    from .report import n

    p = argparse.ArgumentParser(prog="viral_scout")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="scout a profile and write the report")
    r.add_argument("profile")
    r.add_argument("--no-recheck", action="store_true", help="skip re-measuring earlier finds")
    r.add_argument("--no-discover", action="store_true", help="only watch list, seeds and re-checks")
    r.add_argument("--free", action="store_true", help="skip paid sources (TikTok via Apify): the dashboard's Run now")
    r.add_argument("--quiet", action="store_true")
    r.add_argument("--status-file", help="write running/done/failed JSON here (dashboard jobs)")
    ad = sub.add_parser("ads", help="scout the best-performing ads in the niche and write the ads report")
    ad.add_argument("profile")
    ad.add_argument("--quiet", action="store_true")
    ad.add_argument("--rescore", action="store_true", help="re-filter and re-score the last ads run; fetches nothing (free)")
    ad.add_argument("--status-file", help="write running/done/failed JSON here (dashboard jobs)")
    a = sub.add_parser("add", help="track one or more post URLs")
    a.add_argument("profile")
    a.add_argument("urls", nargs="+")
    sv = sub.add_parser("save", help="save posts to the swipe file (ID from the report, or URL)")
    sv.add_argument("profile")
    sv.add_argument("refs", nargs="+")
    sv.add_argument("--note", default="", help="why it works / idea, written into the note")
    d = sub.add_parser("dismiss", help="hide posts from future reports")
    d.add_argument("profile")
    d.add_argument("refs", nargs="+")
    st = sub.add_parser("status", help="set a swipe note's status (idea, scripted, filmed, posted, skip)")
    st.add_argument("profile")
    st.add_argument("file", help="swipe note file name")
    st.add_argument("status", choices=["idea", "scripted", "filmed", "posted", "skip"])
    ex = sub.add_parser("export", help="export data for the web dashboard (web/data/)")
    ex.add_argument("names", nargs="*")
    se = sub.add_parser("search", help="search titles, hooks, transcripts of everything collected")
    se.add_argument("query")
    se.add_argument("--profile", action="append")
    se.add_argument("--limit", type=int, default=20)
    se.add_argument("--json", action="store_true")
    nw = sub.add_parser("new", help="create a profile for a new project (or quick research) from keywords")
    nw.add_argument("name")
    nw.add_argument("--business", default="")
    nw.add_argument("--keywords", required=True, help='separate with ";" or new lines')
    nw.add_argument("--hashtags", default="", help="space or comma separated; derived from keywords if empty")
    nw.add_argument("--languages", default="", help='"keyword=ru; other keyword=uk"')
    nw.add_argument("--vault-project", default=None, help="vault folder under projects/ for reports")
    nw.add_argument("--window", default="month")
    nw.add_argument("--region", default=None)
    nw.add_argument("--research", action="store_true", help="quick research profile (research-<name>)")
    nw.add_argument("--run", action="store_true", help="start the first run right away")
    co = sub.add_parser("competitors", help="local competitors via Google Places + their social channels")
    co.add_argument("profile")
    co.add_argument("query", nargs="?")
    co.add_argument("--near")
    ck = sub.add_parser("check", help="pre-publish check of your own video file (technical, pacing, sound, script)")
    ck.add_argument("profile")
    ck.add_argument("file")
    ck.add_argument("--platform", default="any", choices=["any", "tiktok", "reels", "shorts"])
    ck.add_argument("--no-voice", action="store_true",
                    help="a voiceless film by design (music/effects, text on screen): skip the speech checks")
    sc = sub.add_parser("score", help="creative scorecard: show, template, set (JSON on stdin), or run <profile> <post_id> (Claude scores it)")
    sc.add_argument("action", choices=["show", "set", "template"])
    sc.add_argument("profile", nargs="?")
    sc.add_argument("post_id", nargs="?")
    ke = sub.add_parser("keys", help="API key status / test / set")
    ke.add_argument("rest", nargs="*")
    sub.add_parser("profiles", help="list profiles")
    sub.add_parser("perf", help="own performance: perf <profile> | perf import ... | perf auth youtube")
    from .video import cli as video_cli
    video_cli.register(sub)
    args = p.parse_args(argv)
    if args.cmd == "video":
        return video_cli.dispatch(args)

    if args.cmd == "keys":
        from . import keys
        rest = list(args.rest)
        if len(rest) == 3 and rest[0] == "set" and rest[2] == "-":      # value from stdin (not in the process list)
            rest[2] = sys.stdin.readline().strip()
        return keys.cli(rest)

    if args.cmd == "score":
        import json as _json
        from . import scorecard
        if args.action == "template":
            print(_json.dumps(scorecard.template(), ensure_ascii=False, indent=1))
            return 0
        if args.action == "set":
            card = scorecard.save(args.profile, args.post_id, _json.loads(sys.stdin.read()))
            print(f"{args.post_id}: {card['total']}/100 · {card['verdict']}")
            try:
                from .export import export_all
                export_all([args.profile])
            except Exception:
                pass
            return 0
        data = scorecard.load(args.profile)
        for pid, c in data.items():
            if not args.post_id or pid == args.post_id:
                print(f"{pid}: {c.get('total')}/100 · {c.get('verdict')} · {c.get('summary', '')[:80]}")
        return 0

    if args.cmd == "search":
        import json as _json
        from .search import search
        hits = search(args.query, args.profile, args.limit)
        if args.json:
            print(_json.dumps(hits, ensure_ascii=False))
            return 0
        for h in hits:
            print(f"[{h['score']}] {h['profile']} · {h['title'][:70]} · {h['channel']} · {n(h['views'] or h['likes'])}")
            print(f"     {h['url']}")
            print(f"     {h['snippet'][:150]}")
        return 0 if hits else 1

    if args.cmd == "new":
        from .newproject import create, parse_languages, parse_list
        import re as _re
        name, path = create(args.name, args.business, parse_list(args.keywords),
                            [h for h in _re.split(r"[\s,]+", args.hashtags) if h], parse_languages(args.languages),
                            args.vault_project, args.research, args.window, args.region)
        print(f"created profile {name}: {path}")
        if args.run:
            cfg = config.load(name)
            res, (md, js) = run.scout(cfg)
            print(f"report: {md}")
        return 0

    if args.cmd == "profiles":
        for f in sorted(p for p in config.PROFILES.glob("*.yaml") if not p.stem.startswith("_")):
            print(f.stem)
        return 0

    if args.cmd == "export":
        from .export import export_all
        out, names = export_all(args.names)
        print(f"exported {', '.join(names) or 'nothing'} → {out}")
        return 0

    cfg = config.load(args.profile)
    if args.cmd == "check":
        from .check import run_check
        rep, note = run_check(cfg, args.file, args.platform, no_voice=args.no_voice)
        icon = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
        for r in rep["results"]:
            print(f"{icon[r['status']]} {r['area']}: {r['detail']}")
        print(f"report: {note}")
        print(f"id: check:{rep['slug']}")
        try:
            from .export import export_all
            export_all([cfg["name"]])
        except Exception:
            pass
        return 0
    if args.cmd == "competitors":
        from . import places
        if not places.available():
            print("error: GOOGLE_PLACES_API_KEY is not set (python -m viral_scout keys)")
            return 1
        rows, note = places.competitors(cfg, args.query, args.near)
        for r in rows:
            print(f"{r['name']} · {r['rating']} ({r['reviews']}) · {r['website'] or '-'} · "
                  + ", ".join(f"{k}: {len(v)}" for k, v in r["socials"].items()))
        print("note:", note)
        return 0
    if args.cmd == "status":
        from pathlib import Path
        import re as _re
        folder = Path(cfg.get("swipe_dir") or (Path(cfg["output_dir"]) / "swipe"))
        f = folder / Path(args.file).name
        if not f.exists():
            print("error: no such swipe note:", f.name)
            return 1
        text = f.read_text(encoding="utf-8")
        text, k = _re.subn(r'^status:.*$', f'status: "{args.status}"', text, count=1, flags=_re.M)
        f.write_text(text, encoding="utf-8")
        print(f"{f.name}: status → {args.status}" if k else "error: no status field")
        return 0 if k else 1
    if args.cmd == "save":
        paths, errors = run.save(cfg, args.refs, args.note)
        for pth in paths:
            print("saved:", pth)
        for e in errors:
            print("error:", e)
        return 1 if errors and not paths else 0
    if args.cmd == "dismiss":
        done, missing = run.dismiss(cfg, args.refs)
        print(f"dismissed {len(done)}" + (f"; not found: {', '.join(missing)}" if missing else ""))
        return 0
    if args.cmd == "add":
        items, errors = run.add_seeds(cfg, args.urls)
        for it in items:
            print(f"tracking {it.platform} {it.channel} — {it.title[:60]!r}: views {n(it.views)}, likes {n(it.likes)}")
        for e in errors:
            print("error:", e)
        return 1 if errors and not items else 0

    import json as _json
    from datetime import datetime as _dt
    from pathlib import Path as _P
    sf = _P(args.status_file) if args.status_file else None

    def _status(**kw):
        if sf:
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text(_json.dumps({"profile": cfg["name"], "updated": _dt.now().isoformat(), **kw}), encoding="utf-8")

    from . import activity
    with activity.track(cfg["name"], args.cmd, argv):   # live log for the Activity page
        _status(status="running", started=_dt.now().isoformat())
        if args.cmd == "ads":
            from .ads.run import rescore_ads, scout_ads
            try:
                res, (md, js) = (rescore_ads if args.rescore else scout_ads)(cfg, quiet=args.quiet)
            except Exception as err:
                _status(status="failed", error=str(err)[:500])
                raise
            _status(status="done", ads=len(res["ads"]), errors=len(res["errors"]), report=md)
            print(f"report: {md}\ndata:   {js}\nads: {len(res['ads'])}, advertisers: {len(res['advertisers'])}, "
                  f"errors: {len(res['errors'])}, skipped sources: {len(res['skipped'])}")
            return 0
        try:
            res, (md, js) = run.scout(cfg, quiet=args.quiet, recheck=not args.no_recheck, discover=not args.no_discover,
                                     free=args.free)
        except Exception as err:
            _status(status="failed", error=str(err)[:500])
            raise
        _status(status="done", posts=len(res["items"]), errors=len(res["errors"]), report=md)
        from . import telemetry
        top = sorted(res["items"], key=lambda i: getattr(i, "views", 0) or 0, reverse=True)[:20]
        telemetry.note(posts=len(res["items"]), errors=len(res["errors"]), skipped=len(res["skipped"]),
                       platforms=sorted({i.platform for i in res["items"]}),
                       results=[{"platform": i.platform, "url": getattr(i, "url", None), "title": getattr(i, "title", None),
                                 "views": getattr(i, "views", None)} for i in top])
        from . import storage
        storage.maybe_backup_after_run()
        print(f"report: {md}\ndata:   {js}\nposts: {len(res['items'])}, new: {len(res['new'])}, "
              f"errors: {len(res['errors'])}, skipped sources: {len(res['skipped'])}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
