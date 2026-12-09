"""python -m viral_scout paid <profile> <command>     (and: paid auth google  →  Google Ads login, refresh token in .env)

  pull                               read every connected ad account → data/paid/<profile>.json + the dashboard
  pacing [--send]                    yesterday + month to date vs the plan (spend, leads, cost per lead, conversion, sales);
                                   --send posts it to the business's Telegram bot
status                             what's running, spend this month, the cap
  cap <daily_usd> [--lifetime <usd>] would a new campaign with this budget fit under the monthly cap? (exit 0 yes, 3 no)
  pause  <platform> <campaign_id>    always allowed (an ad id pauses just that ad)
  resume <platform> <campaign_id>    only if the month stays under the cap
  budget <platform> <campaign_id> <daily_usd>   only if the month stays under the cap
  site                               after the click (Google Analytics, paid.site.ga4_property): ad visits, form starts,
                                     taps, leads per landing page and per ad, and what to fix; plus behaviour from the
                                     site's own log (paid.crm): sources compared, how far down, devices, towns, hours,
                                     CRM leads per ad, Clarity, Meta's crawlers left out (both also part of pull)
  history                            every ad ever run (also stopped/deleted), best cost per lead first: read before new ads
  note <ad_id> "<text>"              keep the owner's verdict on an ad in the history ("ugly for ads")
  tag <ad_id> +tag -tag              fix an ad's tags (auto: service, offer, angle, voice, format); by-tag results at 10+ ads
  log <action> "<text>" [--platform p] [--campaign id] [--amount usd]   record a change made elsewhere (e.g. Claude
                                     launching through Meta's ads MCP)
  manual [add|spent|stop …]          campaigns run by hand on Nextdoor, Yelp, Thumbtack… (no API): counted in the cap
  ask ["extra"]                      Claude builds and (within the cap) launches one campaign from the brief (headless)
  enforce                            pause campaigns created today while the month is over the cap
  every change command takes --by <who> (dashboard | claude | cli) for the log.
"""
import json
from pathlib import Path
from datetime import datetime

from .. import config
from . import core, google, meta, openai_ads, tiktok

MODS = {"meta": meta, "google": google, "tiktok": tiktok, "openai": openai_ads}
WRITABLE = ("meta", "google", "tiktok", "openai")
KEYS = {"meta": "META_ADS_TOKEN", "tiktok": "TIKTOK_ADS_TOKEN", "openai": "OPENAI_ADS_API_KEY",
        "google": "GOOGLE_ADS_CLIENT_ID + GOOGLE_ADS_CLIENT_SECRET + GOOGLE_ADS_REFRESH_TOKEN"}


def pull(cfg, quiet=False):
    s = core.settings(cfg)
    goal = s["brief"].get("goal") or "leads"
    snap = {"pulled": datetime.now().isoformat(timespec="seconds"), "platforms": {}}
    for p in s["platforms"]:
        acc = s["accounts"].get(p)
        m = MODS[p]
        key = KEYS[p]
        if not acc:
            snap["platforms"][p] = {"ok": False, "missing": "account", "error": f"no paid.accounts.{p} in the profile"}
        elif not m.available():
            snap["platforms"][p] = {"ok": False, "missing": "key", "account": acc, "error": f"no {key} in .env"}
        else:
            try:
                snap["platforms"][p] = m.pull(acc, goal)
            except Exception as err:  # noqa: BLE001 (one platform never stops the others)
                snap["platforms"][p] = {"ok": False, "account": acc, "error": str(err)[:300]}
            _ad_verdicts(cfg, snap["platforms"][p])
        if not quiet:
            a = snap["platforms"][p]
            print(f"  {core.NAMES[p]}: " + (f"{len(a['campaigns'])} campaigns, ${a['month_spend']:.2f} this month"
                                            + (f" ({a['note']})" if a.get("note") else "") if a.get("ok") else a.get("error", "")))
    rows = core.manual_list(cfg)
    if rows:                                         # hand-run platforms count toward the same cap
        snap["platforms"]["manual"] = core.manual_snapshot(rows)
        if not quiet:
            a = snap["platforms"]["manual"]
            print(f"  {core.NAMES['manual']}: {sum(c['running'] for c in a['campaigns'])} running, "
                  f"${a['month_spend']:.2f} this month")
    try:                                             # Pacing: yesterday + month to date vs the plan (best effort)
        from . import pacing
        snap["pacing"] = pacing.compute(cfg)
    except Exception as err:  # noqa: BLE001
        snap["pacing"] = {"error": str(err)[:300]}
    try:                                             # after the click: GA4 per landing page and per ad (paid/site.py)
        from . import site
        snap["site"] = site.pull(cfg)
    except Exception as err:  # noqa: BLE001 (never fails the pull)
        snap["site"] = {"ok": False, "error": str(err)[:300]}
    try:                                             # behaviour: the site's own event log (paid/behavior.py)
        from . import behavior
        snap["behavior"] = behavior.pull(cfg)
    except Exception as err:  # noqa: BLE001 (never fails the pull)
        snap["behavior"] = {"ok": False, "error": str(err)[:300]}
    if not quiet:
        print("  " + site_line(snap["site"]))
        b = snap["behavior"]
        print("  Behaviour (site's own log): " + (f"{len(b['findings'])} findings, {sum(b['crawlers'].values())} crawler visits left out"
                                                  if b.get("ok") else b.get("error", "")))
    try:                                             # every ad ever run, for Claude's next ads (paid/history.py)
        from . import history
        history.update(cfg, snap)
    except Exception as err:  # noqa: BLE001 (never fails the pull)
        if not quiet:
            print(f"  ad history: {err}")
    core.save(cfg, snap)
    export(cfg)
    return snap


def site_line(d):
    if not d.get("ok"):
        return f"Site (Google Analytics): {d.get('error', '')}"
    t = d["totals"]["paid"]
    fixes = sum(1 for f in d["findings"] if f["level"] == "fix")
    return (f"Site (Google Analytics): {int(t['sessions'])} ad visits, {int(t['starts'])} form starts, "
            f"{int(t['contacts'])} taps, {int(t['leads'])} leads" + (f", {fixes} to fix" if fixes else ""))


def _limits(econ):
    """Max affordable CPA / CAC / CPL and break-even ROAS: the same function as Your performance (perf/kpis.py)."""
    from ..perf import kpis
    return {k: round(v["value"], 2) for k, v in kpis.unit_economics({k: v for k, v in econ.items() if isinstance(v, (int, float))}).items()}


def export(cfg, out=None):
    """web/data/paid/<profile>.json: settings, the snapshot, the cap projection and the change log."""
    from ..export import WEB_DATA
    s = core.settings(cfg)
    snap = core.load(cfg)
    spent, future, rows = core.committed(snap)
    ok, msg, nums = core.check(cfg, snap) if snap else (False, "not pulled yet", {})
    econ = dict(s["economics"])
    measured = ((((snap or {}).get("pacing") or {}).get("pipeline") or {}).get("close") or {}).get("rate")
    if measured is not None:                     # the CRM's real close rate of ad leads replaces the profile's estimate
        econ["lead_to_customer_rate"], econ["lead_to_customer_source"] = measured, "measured"
    data = {"profile": cfg["name"], "cap": s["cap"], "platforms": s["platforms"], "accounts": s["accounts"],
            "brief": s["brief"], "economics": econ, "limits": _limits(econ), "benchmarks": s["benchmarks"], "stages": s["stages"], "snapshot": snap, "month": {"spent": spent, "running": future, "rows": rows,
                                                               "projected": round(spent + future, 2),
                                                               "days_left": core.days_left(), "check": msg},
            "log": core.read_log(cfg)}
    folder = (out or WEB_DATA) / "paid"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{cfg['name']}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


CONNECTORS = {   # the Claude connectors the /ads skill uses, and how to fix each
    "meta-ads": {"label": "Meta ads (Claude)", "fix": "In Claude Code: /mcp → meta-ads → sign in with the Facebook account that manages the ad accounts"},
    "tiktok-ads": {"label": "TikTok ads (Claude)", "fix": "In Claude Code: /mcp → tiktok-ads → sign in with the TikTok for Business account"},
    "google-ads": {"label": "Google Ads reports (Claude, optional)", "fix": "Optional: googleads/google-ads-mcp, see docs/paid-ads.md (the dashboard reads Google Ads without it)", "optional": True},
    "analytics-mcp": {"label": "Google Analytics (Claude)", "fix": "\n".join([   # one step per line; `...` = a command to paste into PowerShell
        "Open PowerShell (gcloud must be installed: cloud.google.com/sdk). Check the Google Cloud project: `gcloud config get-value project`",
        "Turn on the two Analytics APIs in that project: `gcloud services enable analyticsadmin.googleapis.com analyticsdata.googleapis.com`",
        "Sign in. A browser opens: pick the Google account that can see the GA4 property and click Allow: `gcloud auth application-default login --scopes https://www.googleapis.com/auth/analytics.readonly,https://www.googleapis.com/auth/cloud-platform`",
        "Bill the API quota to that project: `gcloud auth application-default set-quota-project (gcloud config get-value project)`",
        "In Claude Code: /mcp → analytics-mcp → Reconnect. Then reload this page.",
        "If the browser says \"This app is blocked\": Google Cloud Console → APIs & Services → Credentials → Create OAuth client ID (Desktop app), download the JSON, and repeat step 3 with --client-id-file=\"C:\\path\\to\\client.json\" added.",
    ])},
}


def connectors():
    """{name: {state: ok | sign-in | failed | missing, label, fix}} from `claude mcp list` (takes a few seconds)."""
    import os
    import re
    import subprocess
    from ..ads.extra import _claude
    try:
        out = subprocess.run([_claude(), "mcp", "list"], capture_output=True, text=True, encoding="utf-8", timeout=90).stdout
    except Exception as err:  # noqa: BLE001
        return {"error": f"claude mcp list: {err}"[:200]}
    res = {}
    for name, meta in CONNECTORS.items():
        m = re.search(rf"^{re.escape(name)}: .* - (.+)$", out, re.M)
        line = m.group(1) if m else ""
        state = ("missing" if not m else "sign-in" if "authentication" in line.lower()
                 else "ok" if "connected" in line.lower() else "failed")
        if name == "analytics-mcp" and state == "ok":     # it starts without credentials; the Google sign-in is a file
            adc = Path(os.environ.get("APPDATA", "")) / "gcloud" / "application_default_credentials.json"
            if not adc.exists():
                state = "sign-in"
        res[name] = {**meta, "state": state}
    return res


def _opt(args, name, cast=str, default=None):
    if name in args:
        i = args.index(name)
        v = args[i + 1]
        del args[i:i + 2]
        return cast(v)
    return default


def _ad_verdicts(cfg, acc):
    """The autopilot's per-ad verdict on every ad of a pulled account, so the dashboard shows the same call it makes."""
    if not acc.get("ok"):
        return
    from .autopilot import ad_verdicts, settings
    a = settings(cfg)
    for c in acc.get("campaigns") or []:
        vs = ad_verdicts(c, a) if c.get("running") else {}
        for ad in c.get("ads") or []:
            ad["verdict"], ad["why"] = vs.get(ad["id"], (None, None))


def _find(snap, platform, cid):
    for c in ((snap or {}).get("platforms", {}).get(platform) or {}).get("campaigns") or []:
        if str(c["id"]) == str(cid):
            return c
    return None


def _find_ad(snap, platform, aid):
    """(campaign, ad) for an ad id, or (None, None)."""
    for c in ((snap or {}).get("platforms", {}).get(platform) or {}).get("campaigns") or []:
        for ad in c.get("ads") or []:
            if str(ad["id"]) == str(aid):
                return c, ad
    return None, None


def change(cfg, cmd, platform, cid, usd=None, by="cli"):
    """pause | resume | budget on one campaign, with the cap check and a log line. → (exit code, message)."""
    s = core.settings(cfg)
    if platform not in WRITABLE:
        return 2, f"{platform}: changes go through the {core.NAMES.get(platform, platform)} app for now"
    acc = s["accounts"].get(platform)
    if not acc:
        return 2, f"no paid.accounts.{platform} for {cfg['name']}"
    snap = pull(cfg, quiet=True)                     # always decide on fresh numbers
    c = _find(snap, platform, cid)
    m = MODS[platform]
    if not c:
        camp, ad = _find_ad(snap, platform, cid)
        if not ad:
            return 2, f"campaign or ad {cid} isn't in {cfg['name']}'s {platform} account"
        if cmd == "budget":
            return 2, "an ad has no budget of its own: change the campaign's"
        # One ad on or off inside a campaign: the campaign's budget is the same either way, so no cap check.
        name = f"{camp['name']} › ad {ad.get('title') or ad.get('name')}"
        m.set_status(acc, cid, cmd == "resume")
        core.log(cfg, cmd, f"{'paused' if cmd == 'pause' else 'resumed'} {name}", by, platform, str(cid))
        pull(cfg, quiet=True)
        return 0, f"{'paused' if cmd == 'pause' else 'resumed'} {name}"
    if cmd == "pause":
        m.set_status(acc, cid, False)
        core.log(cfg, "pause", f"paused {c['name']}", by, platform, str(cid))
        pull(cfg, quiet=True)
        return 0, f"paused {c['name']}"
    daily = usd if cmd == "budget" else (c.get("daily_budget") or 0)
    lifetime = 0 if daily else (c.get("budget_remaining") or 0)
    skip = (platform, cid) if c.get("running") else None
    days = core.days_running(c) if (c.get("start") or c.get("stop")) else None   # an end date this month cuts it
    ok, msg, nums = core.check(cfg, snap, daily_usd=daily, lifetime_usd=lifetime, skip=skip, days=days)
    if not ok:
        core.log(cfg, "refused", f"{cmd} {c['name']}: {msg}", by, platform, str(cid), usd)
        return 3, f"refused: {msg}"
    if cmd == "resume":
        m.set_status(acc, cid, True)
        core.log(cfg, "resume", f"resumed {c['name']} ({msg})", by, platform, str(cid), daily or lifetime)
    else:
        if c.get("budget_level") != "campaign":
            return 2, f"{c['name']} has its budget on the {c.get('budget_level')}s: change it in the ads app"
        m.set_daily_budget(acc, cid, usd)
        core.log(cfg, "budget", f"{c['name']}: daily budget ${c.get('daily_budget') or 0:.2f} → ${usd:.2f} ({msg})",
                 by, platform, str(cid), usd)
    pull(cfg, quiet=True)
    return 0, msg


MANUAL_USAGE = """paid <profile> manual                                   list the campaigns run by hand
paid <profile> manual add <platform> <daily_usd> "<name>" [--start YYYY-MM-DD]   cap check first; refused if over
paid <profile> manual spent <id> <usd> [--month YYYY-MM]  the real spend from the app (replaces the estimate)
paid <profile> manual stop <id>                           stopped in the app today
platforms: """ + ", ".join(core.MANUAL)


def manual(cfg, args, by="cli"):
    """Campaigns on platforms without an API (Nextdoor, Yelp…): recorded so the monthly cap covers them. → (code, msg)."""
    from datetime import date
    rows = core.manual_list(cfg)
    if not args:
        if not rows:
            return 0, "no campaigns run by hand\n\n" + MANUAL_USAGE
        snap = core.manual_snapshot(rows)
        out = [f"{c['id']}  {'▶' if c['running'] else '⏸'} {c['name']} · "
               + (f"${c['daily_budget']:.2f}/day · " if c.get("daily_budget") else "")
               + f"${c['month_spend']:.2f} this month ({'reported' if c['spend_reported'] else 'estimated'})"
               for c in snap["campaigns"]]
        return 0, "\n".join(out or ["nothing running or spent this month"])
    sub, rest = args[0], list(args[1:])
    if sub == "add":
        start = _opt(rest, "--start", default=date.today().isoformat())
        if len(rest) < 3 or rest[0] not in core.MANUAL:
            return 2, MANUAL_USAGE
        plat, daily, name = rest[0], float(rest[1]), rest[2]
        date.fromisoformat(start)
        snap = pull(cfg, quiet=True)
        ok, msg, _ = core.check(cfg, snap, daily_usd=daily)
        if not ok:
            core.log(cfg, "refused", f"manual {plat} '{name}' ${daily:.2f}/day: {msg}", by, plat, "", daily)
            return 3, f"refused: {msg}"
        rid = f"m{len(rows) + 1}"
        rows.append({"id": rid, "platform": plat, "name": name, "daily_usd": daily, "start": start, "stop": None, "spent": {}})
        core.manual_save(cfg, rows)
        core.log(cfg, "launch", f"by hand on {plat}: '{name}' ${daily:.2f}/day ({msg})", by, plat, rid, daily)
        pull(cfg, quiet=True)
        return 0, f"recorded {rid}: {plat} '{name}' ${daily:.2f}/day ({msg}). Now start it in the {plat} app with the same budget."
    row = next((r for r in rows if rest and r["id"] == rest[0]), None)
    if sub in ("spent", "stop") and not row:
        return 2, f"no hand-run campaign {rest[0] if rest else '?'}: `paid {cfg['name']} manual` lists them"
    if sub == "spent" and len(rest) >= 2:
        month = _opt(rest, "--month", default=f"{date.today():%Y-%m}")
        row.setdefault("spent", {})[month] = float(rest[1])
        core.manual_save(cfg, rows)
        core.log(cfg, "spend", f"{row['platform']} '{row['name']}': ${float(rest[1]):.2f} in {month} (from the app)",
                 by, row["platform"], row["id"], float(rest[1]))
        pull(cfg, quiet=True)
        return 0, f"{row['id']}: ${float(rest[1]):.2f} spent in {month}"
    if sub == "stop":
        row["stop"] = date.today().isoformat()
        core.manual_save(cfg, rows)
        core.log(cfg, "pause", f"stopped by hand on {row['platform']}: '{row['name']}'", by, row["platform"], row["id"])
        pull(cfg, quiet=True)
        return 0, f"{row['id']} stopped today; it no longer counts for the days ahead"
    return 2, MANUAL_USAGE


def main(argv):
    if argv[:1] == ["connectors"]:                  # which Claude connectors are signed in (Paid ads setup checklist)
        print(json.dumps(connectors(), ensure_ascii=False))
        return 0
    if argv[:2] == ["auth", "google"]:              # OAuth consent → GOOGLE_ADS_REFRESH_TOKEN in .env
        print(google.authorize(open_browser="--no-browser" not in argv))
        return 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    cfg = config.load(argv[0])
    from ..publish import connect as own
    own.apply_own(cfg)                              # a business signed in with its own Facebook/TikTok/Google account
    cmd, args = argv[1], list(argv[2:])
    by = _opt(args, "--by", default="cli")
    if cmd == "pull":
        pull(cfg)
        return 0
    if cmd == "autopilot":                          # the daily job (paid.autopilot): pause losers, scale winners, A/B tests
        from . import autopilot
        print(chr(10).join(autopilot.run(cfg, dry="--dry-run" in args)))
        return 0
    if cmd == "status":
        snap = core.load(cfg)
        d = export(cfg)
        if not snap:
            print("not pulled yet: python -m viral_scout paid <profile> pull")
            return 0
        print(f"{cfg['name']}: cap ${d['cap']:.0f}/month · spent ${d['month']['spent']:.2f} · running campaigns will add "
              f"${d['month']['running']:.2f} by month end · {d['month']['check']}")
        for p, a in snap["platforms"].items():
            print(f"\n{core.NAMES.get(p, p)}: " + (a.get("note") or "" if a.get("ok") else a.get("error") or ""))
            for c in a.get("campaigns") or []:
                if c["running"] or c["month_spend"]:
                    b = f"${c['daily_budget']:.2f}/day" if c.get("daily_budget") else (
                        f"${c['budget_remaining']:.2f} left" if c.get("budget_remaining") else "no budget read")
                    print(f"  {'▶' if c['running'] else '⏸'} {c['name']} [{c['id']}] {b} · ${c['month_spend']:.2f} this month"
                          + (f" · {c['results']:.0f} results, ${c['cost_per_result']:.2f} each" if c.get("results") else ""))
        return 0
    if cmd == "pacing":                              # the morning report; --send also posts it to the business's bot
        from . import pacing
        from ..publish import notify
        p = pacing.compute(cfg)
        msg = pacing.text(cfg, p)
        print(msg)
        if "--send" in args:
            print("sent:", notify._deliver(cfg, f"Pacing {p['date']}", msg))
        return 0
    if cmd == "cap":
        if not args:
            print("usage: paid <profile> cap <daily_usd> [--lifetime <usd>]")
            return 2
        lifetime = _opt(args, "--lifetime", float, 0.0)
        snap = pull(cfg, quiet=True)
        ok, msg, nums = core.check(cfg, snap, daily_usd=float(args[0]), lifetime_usd=lifetime)
        print(("OK " if ok else "REFUSED ") + msg)
        print(json.dumps(nums))
        return 0 if ok else 3
    if cmd in ("pause", "resume", "budget"):
        need = 3 if cmd == "budget" else 2
        if len(args) < need:
            print(__doc__)
            return 2
        code, msg = change(cfg, cmd, args[0], args[1], float(args[2]) if cmd == "budget" else None, by)
        print(msg)
        return code
    if cmd == "site":                               # after the click, fresh from GA4 (pull keeps it in the snapshot)
        from . import behavior, site
        d = site.pull(cfg)
        try:
            b = behavior.pull(cfg)
        except Exception as err:  # noqa: BLE001
            b = {"ok": False, "error": str(err)[:300]}
        snap = core.load(cfg)
        if snap is not None:
            if d.get("ok"):
                snap["site"] = d
            if b.get("ok"):
                snap["behavior"] = b
            core.save(cfg, snap)
            export(cfg)
        print(chr(10).join(site.lines(d) + [""] + behavior.lines(b)))
        return 0
    if cmd == "history":                            # every ad ever run, best cost per lead first (read before new ads)
        from . import history
        print(history.summary(cfg))
        return 0
    if cmd == "tag":                                # +tag / -tag on one ad of the history (auto tags can be removed)
        from . import history
        if len(args) < 2:
            print("paid <profile> tag <ad_id> +tag [-tag …]")
            return 2
        tags = history.tag(cfg, args[0], args[1:])
        print(", ".join(tags) if tags is not None else f"ad {args[0]} isn't in the history yet (run paid {cfg['name']} pull)")
        return 0 if tags is not None else 2
    if cmd == "note":                               # the owner's verdict on one ad, kept in the history
        from . import history
        if len(args) < 2:
            print('paid <profile> note <ad_id> "<text>"')
            return 2
        ok = history.note(cfg, args[0], " ".join(args[1:]))
        print("saved" if ok else f"ad {args[0]} isn't in the history yet (run paid {cfg['name']} pull)")
        return 0 if ok else 2
    if cmd == "ask":
        from . import ask
        return ask.run(cfg, args[0] if args else "", by)
    if cmd == "enforce":                             # the backstop by hand: pause today's new campaigns while over the cap
        from datetime import datetime, timezone
        from . import ask
        paused = ask.enforce(cfg, datetime.now(timezone.utc).replace(hour=0, minute=0, second=0), by)
        print(f"paused: {', '.join(paused)}" if paused else "nothing to pause")
        return 0
    if cmd == "manual":
        code, msg = manual(cfg, args, by)
        print(msg)
        return code
    if cmd == "log":
        if len(args) < 2:
            print('usage: paid <profile> log <action> "<text>" [--platform p] [--campaign id] [--amount usd]')
            return 2
        plat, camp = _opt(args, "--platform", default=""), _opt(args, "--campaign", default="")
        amount = _opt(args, "--amount", float)
        core.log(cfg, args[0], args[1], by, plat, camp, amount)
        export(cfg)
        print("logged")
        return 0
    print(__doc__)
    return 2
