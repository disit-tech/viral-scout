"""`paid <profile> autopilot [--dry-run]`: the daily paid-ads job. The owner opted in per business with
`paid.autopilot.enabled: true`; it never goes above `paid.monthly_cap_usd`.

profiles/<name>.yaml:

  paid:
    monthly_cap_usd: 150
    autopilot:
      enabled: false            # the owner's switch; off = this job only reports
      at: "08:30"               # daily task time (jobs install-plan)
      target_cost_usd: 40       # what one result (lead, call…) may cost
      min_spend_usd: 20         # no verdict on a campaign before it spent this much this month
      kill_multiple: 2.0        # pause when cost per result > target × this (or no result after target × this)
      zero_result_usd: null     # stricter, for short tests: pause once this much is spent with no result at all
      scale_pct: 20             # raise a winner's daily budget by this % (cost per result < target × 0.7)
      scale_every_days: 4       # at most one raise per campaign in this many days: Meta's learning phase needs 3-5
                                # days to settle after a budget change (marketingskills paid-ads: +20-30%, wait 3-5 days)
      max_daily_usd: 15         # never raise one campaign above this per day
      tests: true               # launch one A/B test when none ran for test_every_days and the cap has room
      test_daily_usd: 5
      test_every_days: 7
      ad_min_impressions: 1000  # per-ad verdicts: no ad is judged before it has this many impressions
      ad_cost_multiple: 2.0     # pause an ad whose cost per lead (or per page view) is > the best sibling's × this
      ad_ctr_floor: 0.5         # no leads or page views to compare yet: pause below this share of the best click rate

Each day: read the accounts → pause losers → raise winners' budgets within the cap → resume campaigns the autopilot
paused for the cap once the month has room again → maybe ask Claude (headless, the /ads skill, `paid ask`) for one
A/B test, which the backstop pauses if it breaks the cap → log every change (`paid <p> log`) → one Telegram report.
Verdicts use this month's numbers per campaign; pausing is always allowed, every increase is checked against the cap.
Inside a campaign that stays on, each ad is judged against its best running sibling (same budget, audience and goal):
the weak ones are paused, the best one never is, so a campaign always keeps at least one ad (ad_verdicts).
"""
from datetime import datetime, timedelta

from . import core

DEFAULTS = {"enabled": False, "at": "08:30", "target_cost_usd": 40.0, "min_spend_usd": 20.0, "kill_multiple": 2.0,
            "zero_result_usd": None, "scale_pct": 20, "scale_every_days": 4, "max_daily_usd": 15.0, "tests": True, "test_daily_usd": 5.0, "test_every_days": 7,
            "ad_min_impressions": 1000, "ad_cost_multiple": 2.0, "ad_ctr_floor": 0.5}
BY = "autopilot"


def settings(cfg):
    p = cfg.get("paid") if isinstance(cfg.get("paid"), dict) else {}
    a = p.get("autopilot") if isinstance(p.get("autopilot"), dict) else {}
    return {**DEFAULTS, **{k: v for k, v in a.items() if k in DEFAULTS and v is not None}}


def verdict(c, a):
    """keep | pause | scale | wait, with the reason. c = one campaign row of a pull."""
    spend, res, cpr = c.get("month_spend") or 0, c.get("results") or 0, c.get("cost_per_result")
    target = float(a["target_cost_usd"])
    if spend < float(a["min_spend_usd"]):
        return "wait", f"${spend:.0f} spent, verdict after ${a['min_spend_usd']:.0f}"
    zero = float(a["zero_result_usd"]) if a.get("zero_result_usd") else target * float(a["kill_multiple"])
    if not res and spend >= zero:
        return "pause", f"${spend:.0f} spent, 0 results (limit ${zero:.0f})"
    if cpr and cpr > target * float(a["kill_multiple"]):
        return "pause", f"${cpr:.0f} per result > ${target * float(a['kill_multiple']):.0f}"
    if cpr and cpr < target * 0.7:
        return "scale", f"${cpr:.0f} per result < ${target * 0.7:.0f}"
    return "keep", f"${cpr:.0f} per result" if cpr else f"${spend:.0f} spent, no result yet"


def ad_verdicts(c, a):
    """{ad_id: (keep | pause | wait, reason)} for the running ads of one campaign.

    Ads share the campaign's budget, audience and goal, so each is judged against the best running sibling with at
    least ad_min_impressions, on the most meaningful number they all have: cost per lead (result) when any judged ad
    has one, else cost per landing page view, else link click rate. The best ad on that number is never paused."""
    ads = [x for x in (c.get("ads") or []) if x.get("running")]
    if len(ads) < 2:
        return {x["id"]: ("keep", "the only running ad: judged with the campaign") for x in ads}
    need = int(a["ad_min_impressions"])
    judged = [x for x in ads if (x.get("impressions") or 0) >= need]
    out = {x["id"]: ("wait", f"{x.get('impressions') or 0:,} impressions, verdict after {need:,}")
           for x in ads if x not in judged}
    if len(judged) < 2:
        for x in judged:
            out[x["id"]] = ("keep", f"no sibling has {need:,} impressions yet to compare with")
        return out
    mult = float(a["ad_cost_multiple"])

    def per(x, key):                                    # cost per result / page view; none at all = everything spent
        n = x.get(key) or 0
        return x["spend"] / n if n else float("inf") if x.get("spend") else None

    if any(x.get("results") for x in judged):
        key, label = "results", "lead"
    elif any(x.get("landing_page_views") for x in judged):
        key, label = "landing_page_views", "page view"
    else:
        key = label = None
    if key:
        best = min(per(x, key) for x in judged if x.get(key))
        for x in judged:
            v = per(x, key)
            if v is not None and v > best * mult:
                got = f"${v:.2f} per {label}" if v != float("inf") else f"no {label} for ${x['spend']:.2f}"
                out[x["id"]] = ("pause", f"{got}, best ad ${best:.2f} (limit × {mult:g})")
            else:
                out[x["id"]] = ("keep", f"${v:.2f} per {label}" + (" (best)" if v == best else "") if v else "no spend yet")
        return out
    ctr = {x["id"]: (x.get("link_clicks") or 0) / x["impressions"] for x in judged}
    best = max(ctr.values())
    floor = float(a["ad_ctr_floor"])
    for x in judged:
        r = ctr[x["id"]]
        if best and r < best * floor:
            out[x["id"]] = ("pause", f"click rate {r:.2%}, best ad {best:.2%} (floor {floor:.0%} of it)")
        else:
            out[x["id"]] = ("keep", f"click rate {r:.2%}" + (" (best)" if r == best else ""))
    return out


def _paused_for_cap(cfg):
    """Campaign ids the autopilot or the backstop paused because of the cap (not for results)."""
    out = {}
    for e in reversed(core.read_log(cfg, 300)):
        key = (e.get("platform"), str(e.get("campaign")))
        if e.get("action") in ("auto-pause", "pause") and "cap" in (e.get("text") or "") and e.get("by") in (BY, "backstop"):
            out[key] = True
        elif e.get("action") in ("resume", "pause") and key in out and e.get("by") not in (BY, "backstop"):
            out.pop(key, None)          # the owner touched it since: leave it to them
    return {k for k, v in out.items() if v}


def _last_test(cfg):
    for e in core.read_log(cfg, 300):
        if e.get("action") == "ask" and e.get("by") == BY:
            try:
                return datetime.fromisoformat(str(e.get("at") or e.get("time"))[:19])
            except ValueError:
                return None
    return None


def run(cfg, dry=False, ask=None, send=None, today=None):
    """Returns the report lines. ask/send are hooks for tests (no Claude, no Telegram)."""
    from .cli import MODS, WRITABLE, pull
    s, a = core.settings(cfg), settings(cfg)
    name = cfg.get("display_name") or cfg["name"]
    lines, changes = [], []
    if not s["accounts"]:
        return [f"{name}: no ad accounts in the profile (paid.accounts): nothing to watch"]
    snap = pull(cfg, quiet=True)
    for plat, acc in snap["platforms"].items():
        if not acc.get("ok") and plat in s["accounts"]:
            lines.append(f"{core.NAMES[plat]}: can't read the account ({acc.get('error', '')[:160]})")
    live = a["enabled"] and s["cap"] > 0 and not dry
    mode = "autopilot ON" if live else "dry run" if dry else "report only (paid.autopilot.enabled is off)" if not a["enabled"] else "report only (no monthly cap)"

    def change(kind, plat, c, text, fn):
        changes.append(f"{kind} {c['name']}: {text}")
        if live:
            fn()
            core.log(cfg, kind, f"{c['name']}: {text}", BY, plat, str(c["id"]))

    # 1. losers out, winners up (within the cap)
    for plat, acc in snap["platforms"].items():
        if plat not in WRITABLE or not acc.get("ok"):
            continue
        accid = s["accounts"][plat]
        for c in acc.get("campaigns") or []:
            if not c.get("running"):
                continue
            v, why = verdict(c, a)
            lines.append(f"{core.NAMES[plat]} · {c['name']}: {v} ({why})")
            if v != "pause":                            # the campaign stays: weed out its weak ads
                ads = {x["id"]: x for x in c.get("ads") or []}
                for aid, (av, awhy) in ad_verdicts(c, a).items():
                    ad = ads[aid]
                    title = ad.get("title") or ad.get("name") or aid
                    lines.append(f"  ad · {title}: {av} ({awhy})")
                    if av == "pause":
                        change("pause", plat, {"id": aid, "name": f"{c['name']} › ad {title}"}, awhy,
                               lambda p=plat, i=aid, acc=accid: MODS[p].set_status(acc, i, False))
            if v == "pause":
                change("pause", plat, c, why, lambda p=plat, c=c, acc=accid: MODS[p].set_status(acc, c["id"], False))
            elif v == "scale" and c.get("daily_budget") and c.get("budget_level") == "campaign":
                last = _last_budget_change(cfg, c["id"])
                wait = float(a["scale_every_days"] or 0)
                if last is not None and wait and (datetime.now() - last).total_seconds() < wait * 86400:
                    lines.append(f"  not raised: last budget change {last:%Y-%m-%d}, waiting {wait:.0f} days for Meta's learning to settle")
                    continue
                new = round(min(c["daily_budget"] * (1 + float(a["scale_pct"]) / 100), float(a["max_daily_usd"])), 2)
                if new <= c["daily_budget"]:
                    continue
                ok, msg, _ = core.check(cfg, snap, daily_usd=new, skip=(plat, c["id"]), today=today)
                if ok:
                    change("budget", plat, c, f"${c['daily_budget']:.2f} → ${new:.2f}/day ({why}; {msg})",
                           lambda p=plat, c=c, acc=accid, n=new: MODS[p].set_daily_budget(acc, c["id"], n))
                else:
                    lines.append(f"  not raised: {msg}")
    if live and changes:
        snap = pull(cfg, quiet=True)

    # 2. campaigns paused for the cap come back when the month has room
    held = _paused_for_cap(cfg)
    for plat, acc in snap["platforms"].items():
        if plat not in WRITABLE or not acc.get("ok"):
            continue
        for c in acc.get("campaigns") or []:
            if c.get("running") or (plat, str(c["id"])) not in held or not c.get("daily_budget"):
                continue
            ok, msg, _ = core.check(cfg, snap, daily_usd=c["daily_budget"], today=today)
            if ok:
                change("resume", plat, c, f"the cap has room again ({msg})",
                       lambda p=plat, c=c: MODS[p].set_status(s["accounts"][p], c["id"], True))

    # 3. one A/B test when none ran lately and the cap has room
    test_note = ""
    if a["tests"]:
        last = _last_test(cfg)
        due = not last or (datetime.now() - last) >= timedelta(days=int(a["test_every_days"]))
        ok, msg, _ = core.check(cfg, snap, daily_usd=float(a["test_daily_usd"]), today=today)
        if not due:
            test_note = f"next A/B test after {(last + timedelta(days=int(a['test_every_days']))):%b %d}"
        elif not ok:
            test_note = f"no A/B test: {msg}"
        else:
            best = sorted((c for acc in snap["platforms"].values() if acc.get("ok") for c in acc.get("campaigns") or []
                           if c.get("results")), key=lambda c: c.get("cost_per_result") or 1e9)[:1]
            extra = (f"A/B TEST from the daily autopilot: one new campaign at ${float(a['test_daily_usd']):.0f}/day that tests ONE "
                     f"change (a new hook/creative or audience) against " + (f"the best campaign so far, '{best[0]['name']}' "
                     f"(${best[0]['cost_per_result']:.0f} per result)" if best else "the brief's default") +
                     f". Target cost per result ${float(a['target_cost_usd']):.0f}. Name it 'TEST <date> <what changes>'.")
            test_note = f"A/B test: {'asking Claude to launch one' if live else 'would ask Claude for one'} at ${float(a['test_daily_usd']):.0f}/day ({msg})"
            if live:
                (ask or _ask)(cfg, extra)

    spent, future, _ = core.committed(snap, today)
    head = [f"{name} · paid ads · {mode}",
            f"This month: ${spent:.2f} spent, ${spent + future:.0f} projected of ${s['cap']:.0f} cap"]
    body = head + (["Changes:", *[f"  {x}" for x in changes]] if changes else ["No changes."]) + lines + ([test_note] if test_note else [])
    pc = snap.get("pacing") or {}
    if pc.get("days"):                               # Pacing: yesterday + month to date vs the plan (paid/pacing.py)
        from . import pacing
        body += ["", *pacing.text(cfg, pc).splitlines()]
    if not dry:
        _report(cfg, body, send)
    return body


def _last_budget_change(cfg, cid):
    """When this campaign's budget last changed (anyone: autopilot, dashboard, Claude), from the change log."""
    for e in core.read_log(cfg, limit=500):            # newest first
        if e.get("action") in ("budget", "launch") and str(e.get("campaign")) == str(cid) and e.get("at"):
            try:
                return datetime.fromisoformat(e["at"][:19])
            except ValueError:
                return None
    return None


def _ask(cfg, extra):
    from . import ask
    ask.run(cfg, extra, by=BY, log=lambda *_: None)


def _report(cfg, body, send=None):
    from ..publish import notify
    try:
        (send or notify._deliver)(cfg, "paid ads report", "\n".join(body))
    except Exception as e:  # noqa: BLE001 (a report that can't go out never breaks the job)
        core.log(cfg, "report", f"report not delivered: {e}", BY)
