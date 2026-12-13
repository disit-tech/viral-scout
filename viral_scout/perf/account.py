"""Account-level daily numbers per platform: what each platform's own dashboard shows (Facebook Professional dashboard
"Views", 3-second views, watch time, follows; Instagram, YouTube and Threads account insights), next to our own
publishing activity, so the decisions use the same numbers the owner sees. Official APIs only, own accounts only.

  Facebook   GET /{page-id}/insights?metric=...&period=day           (read_insights; max 93 days a call)
             GET /{page-id}/insights?metric=page_media_view&breakdown=is_from_ads   views from ads vs organic
             GET /{page-id}/published_posts                          the Page's posts (publishing activity)
  Instagram  GET /{ig-user-id}/insights?metric=reach|follower_count&period=day; views per day (metric_type=total_value)
  YouTube    Analytics reports, dimensions=day (views, watch minutes, subscribers, likes, comments, shares)
  Threads    GET graph.threads.net/{user-id}/threads_insights?metric=views (daily) + followers_count
  Ours       data/publish/<p>/published.jsonl: films and text posts we put out, per day and platform

TikTok and LinkedIn have no organic stats API we can use (TikTok posts are drafts finished by hand; LinkedIn's page
stats need the Community Management app, still on the Development tier): they are listed as skipped with what to do.

Stored in perf_daily (platform, date, metric) → value; a re-pull overwrites (the last days keep changing for ~2 days).
Dates are the platform's own day (Facebook's day ends 08:00 UTC = midnight Pacific; YouTube: Pacific).
"""
import json
import os
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import requests

from .. import usage

GRAPH = "https://graph.facebook.com/" + os.environ.get("META_GRAPH_VERSION", "v26.0")
THREADS = "https://graph.threads.net/v1.0"

# our name → Facebook Page metric (checked Dec 2026, Graph API v26: page_impressions* are gone, page_media_view is
# the dashboard's "Views"; page_video_views = 3-second video views; page_video_view_time is in ms)
FB_DAILY = {
    "views": "page_media_view",
    "viewers": "page_total_media_view_unique",
    "video_views_3s": "page_video_views",
    "video_views_3s_organic": "page_video_views_organic",
    "video_views_3s_paid": "page_video_views_paid",
    "video_complete_30s": "page_video_complete_views_30s",
    "watch_time_s": "page_video_view_time",
    "engagements": "page_post_engagements",
    "follows": "page_daily_follows_unique",
    "unfollows": "page_daily_unfollows_unique",
    "page_visits": "page_views_total",
}
YT_DAILY = ["views", "estimatedMinutesWatched", "averageViewDuration", "subscribersGained", "subscribersLost", "likes",
            "comments", "shares"]
LABELS = {
    "views": "Views (the platform's own count)", "views_organic": "Views, organic", "views_paid": "Views, from ads",
    "viewers": "Viewers (unique)", "video_views_3s": "3-second video views", "video_views_3s_organic": "3-s views, organic",
    "video_views_3s_paid": "3-s views, from ads", "video_complete_30s": "30-second / complete views",
    "watch_time_s": "Watch time (s)", "engagements": "Engagements", "follows": "New follows", "unfollows": "Unfollows",
    "page_visits": "Page visits", "followers": "Followers (total)", "reach": "Reach", "posts": "Posts (platform)",
    "posts_video": "Video posts (platform)", "our_films": "Films we posted", "our_posts": "Text posts we posted",
    "likes": "Likes", "comments": "Comments", "shares": "Shares", "subscribers_gained": "Subscribers gained",
    "subscribers_lost": "Subscribers lost",
}

SCHEMA = "create table if not exists perf_daily (platform text, date text, metric text, value real, updated text, " \
         "primary key (platform, date, metric))"


# ---- storage --------------------------------------------------------------------------------------------------------
def _db(path):
    db = sqlite3.connect(path)
    db.execute(SCHEMA)
    return db


def save(path, platform, rows):
    """rows: {date: {metric: value}} → perf_daily (overwrites the same platform/date/metric)."""
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    db = _db(path)
    for d, vals in rows.items():
        for m, v in vals.items():
            if isinstance(v, (int, float)):
                db.execute("insert or replace into perf_daily values (?,?,?,?,?)", (platform, d, m, float(v), now))
    db.commit()
    db.close()


def load(path, days=90, today=None):
    """{platform: {date: {metric: value}}} for the last `days` days."""
    since = str((today or date.today()) - timedelta(days=days))
    db = _db(path)
    out = defaultdict(lambda: defaultdict(dict))
    for p, d, m, v in db.execute("select platform, date, metric, value from perf_daily where date >= ?", (since,)):
        out[p][d][m] = v
    db.close()
    return {p: dict(v) for p, v in out.items()}


# ---- facebook -------------------------------------------------------------------------------------------------------
def _fb(path, params, errors, base=GRAPH, token_env="FB_PAGE_TOKEN"):
    usage.add("fb_insights_requests")
    try:
        d = requests.get(f"{base}/{path}", params={**params, "access_token": os.environ[token_env]}, timeout=30).json()
    except (requests.RequestException, ValueError) as err:
        errors.append(f"{path}: {err}")
        return None
    if "error" in d:
        return {"_error": d["error"].get("message", "error")}
    return d


def _windows(days, step=90):
    """[(since, until)] unix pairs covering the last `days` days, at most `step` days each (Meta allows 93)."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    out = []
    while start < end:
        stop = min(end, start + timedelta(days=step))
        out.append((int(start.timestamp()), int(stop.timestamp())))
        start = stop
    return out


def _local_day(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00").replace("+0000", "+00:00")).astimezone().date().isoformat()


def facebook(days, errors):
    pid = os.environ["FB_PAGE_ID"]
    rows = defaultdict(dict)
    for since, until in _windows(days):
        for name, metric in FB_DAILY.items():
            d = _fb(f"{pid}/insights", {"metric": metric, "period": "day", "since": since, "until": until}, errors)
            if not d or "_error" in d:
                if d:
                    errors.append(f"facebook {metric}: {d['_error'][:120]}")
                continue
            for row in d.get("data") or []:
                for v in row.get("values") or []:
                    val = v.get("value")
                    if isinstance(val, (int, float)):
                        rows[_fb_day(v)][name] = val / 1000 if name == "watch_time_s" else val
        d = _fb(f"{pid}/insights", {"metric": "page_media_view", "period": "day", "since": since, "until": until,
                                    "breakdown": "is_from_ads"}, errors)
        if d and "_error" not in d:
            for row in d.get("data") or []:
                for v in row.get("values") or []:
                    if isinstance(v.get("value"), (int, float)):
                        k = "views_paid" if str(v.get("is_from_ads")) == "1" else "views_organic"
                        rows[_fb_day(v)][k] = rows[_fb_day(v)].get(k, 0) + v["value"]
    # publishing activity as Facebook sees it (every post, ours or by hand)
    after, n, cutoff = None, 0, (date.today() - timedelta(days=days)).isoformat()
    counts = defaultdict(lambda: [0, 0])
    while n < 20:
        n += 1
        params = {"fields": "id,created_time,status_type", "limit": 100}
        if after:
            params["after"] = after
        d = _fb(f"{pid}/published_posts", params, errors)
        if not d or "_error" in d:
            if d:
                errors.append(f"facebook posts: {d['_error'][:120]}")
            break
        old = False
        for p in d.get("data") or []:
            day = _local_day(p["created_time"])
            if day < cutoff:
                old = True
                break
            counts[day][0] += 1
            counts[day][1] += 1 if "video" in (p.get("status_type") or "") else 0
        after = ((d.get("paging") or {}).get("cursors") or {}).get("after")
        if old or not after or not (d.get("paging") or {}).get("next"):
            break
    for day in {str(date.today() - timedelta(days=i)) for i in range(days)}:
        rows[day]["posts"], rows[day]["posts_video"] = counts[day] if day in counts else (0, 0)
    d = _fb(pid, {"fields": "followers_count"}, errors)
    if d and "_error" not in d and isinstance(d.get("followers_count"), int):
        rows[str(date.today())]["followers"] = d["followers_count"]
    return dict(rows)


def _fb_day(v):
    """The day a Facebook daily value covers: end_time is the END of the day (08:00 UTC), so the day before it."""
    return str(date.fromisoformat(v["end_time"][:10]) - timedelta(days=1))


# ---- instagram ------------------------------------------------------------------------------------------------------
def instagram(days, errors, have=None):
    uid = os.environ["IG_GRAPH_USER_ID"]
    rows = defaultdict(dict)
    days = min(days, 30)                                  # follower_count: last 30 days only; reach: 30 per call
    since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    until = int(datetime.now(timezone.utc).timestamp())
    for metric in ("reach", "follower_count"):
        d = _fb(f"{uid}/insights", {"metric": metric, "period": "day", "since": since, "until": until}, errors,
                token_env="IG_GRAPH_TOKEN")
        if not d or "_error" in d:
            if d:
                errors.append(f"instagram {metric}: {d['_error'][:120]}")
            continue
        for row in d.get("data") or []:
            for v in row.get("values") or []:
                if isinstance(v.get("value"), (int, float)):
                    rows[_fb_day(v)]["reach" if metric == "reach" else "follows"] = v["value"]
    # views, likes, comments, shares: total_value only, so one call per day (only days not stored yet + the last 3)
    for i in range(1, days + 1):
        day = date.today() - timedelta(days=i)
        if have and str(day) in have and i > 3:
            continue
        s = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
        d = _fb(f"{uid}/insights", {"metric": "views,likes,comments,shares,profile_views", "period": "day",
                                    "metric_type": "total_value", "since": s, "until": s + 86400}, errors,
                token_env="IG_GRAPH_TOKEN")
        if not d or "_error" in d:
            if d:
                errors.append(f"instagram views: {d['_error'][:120]}")
            break
        for row in d.get("data") or []:
            val = (row.get("total_value") or {}).get("value")
            if isinstance(val, (int, float)):
                rows[str(day)]["page_visits" if row["name"] == "profile_views" else row["name"]] = val
    d = _fb(uid, {"fields": "followers_count,media_count"}, errors, token_env="IG_GRAPH_TOKEN")
    if d and "_error" not in d and isinstance(d.get("followers_count"), int):
        rows[str(date.today())]["followers"] = d["followers_count"]
    d = _fb(f"{uid}/media", {"fields": "timestamp,media_product_type", "limit": 100}, errors, token_env="IG_GRAPH_TOKEN")
    if d and "_error" not in d:
        cutoff = str(date.today() - timedelta(days=days))
        for i in range(days):
            rows[str(date.today() - timedelta(days=i))].setdefault("posts", 0)
        for m in d.get("data") or []:
            day = _local_day(m["timestamp"])
            if day >= cutoff:
                rows[day]["posts"] = rows[day].get("posts", 0) + 1
    return dict(rows)


# ---- youtube --------------------------------------------------------------------------------------------------------
def youtube(days, errors):
    from . import youtube as Y
    tok = Y.access_token(errors)
    if not tok:
        return {}
    end = date.today() - timedelta(days=1)
    rows = Y._report(tok, {"startDate": str(end - timedelta(days=days)), "endDate": str(end), "dimensions": "day",
                           "metrics": ",".join(YT_DAILY), "sort": "day"}, errors)
    if not isinstance(rows, list):
        if rows:
            errors.append(f"youtube daily: {rows['_error'][:120]}")
        return {}
    out = {}
    for r in rows:
        out[r["day"]] = {"views": r.get("views"), "watch_time_s": (r.get("estimatedMinutesWatched") or 0) * 60,
                         "avg_view_s": r.get("averageViewDuration"), "subscribers_gained": r.get("subscribersGained"),
                         "subscribers_lost": r.get("subscribersLost"), "likes": r.get("likes"),
                         "comments": r.get("comments"), "shares": r.get("shares")}
    return out


# ---- threads --------------------------------------------------------------------------------------------------------
def threads(env, days, errors):
    os.environ["_THREADS_TOKEN"] = env["THREADS_ACCESS_TOKEN"]
    uid = env["THREADS_USER_ID"]
    since = int((datetime.now(timezone.utc) - timedelta(days=min(days, 90))).timestamp())
    until = int(datetime.now(timezone.utc).timestamp())
    rows = defaultdict(dict)
    d = _fb(f"{uid}/threads_insights", {"metric": "views", "since": since, "until": until}, errors, base=THREADS,
            token_env="_THREADS_TOKEN")
    if d and "_error" not in d:
        for row in d.get("data") or []:
            for v in row.get("values") or []:
                if isinstance(v.get("value"), (int, float)):
                    rows[_fb_day(v)]["views"] = v["value"]
    elif d:
        errors.append(f"threads views: {d['_error'][:120]}")
    d = _fb(f"{uid}/threads_insights", {"metric": "followers_count"}, errors, base=THREADS, token_env="_THREADS_TOKEN")
    if d and "_error" not in d:
        for row in d.get("data") or []:
            val = (row.get("total_value") or {}).get("value")
            if isinstance(val, (int, float)):
                rows[str(date.today())]["followers"] = val
    return dict(rows)


# ---- ours -----------------------------------------------------------------------------------------------------------
def ours(cfg, days):
    """{platform: {date: {our_films, our_posts}}} from what the posting job logged (local dates)."""
    from ..publish.auto import data_dir
    f = data_dir(cfg) / "published.jsonl"
    out = defaultdict(lambda: defaultdict(lambda: {"our_films": 0, "our_posts": 0}))
    cutoff = str(date.today() - timedelta(days=days))
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                day = _local_day(r["time"])
            except (ValueError, KeyError, TypeError):
                continue
            if day < cutoff or not r.get("platform"):
                continue
            out[r["platform"]][day]["our_films" if r.get("video") else "our_posts"] += 1
    return {p: dict(v) for p, v in out.items()}


# ---- pull + summary -------------------------------------------------------------------------------------------------
def pull(cfg, errors, skipped, days=90):
    """Pull every platform this business has keys for into perf_daily. Returns {platform: days stored}."""
    from ..publish import core, pack
    path, got = cfg["db"], {}
    have = load(path, days)
    jobs = []
    if os.environ.get("FB_PAGE_TOKEN") and os.environ.get("FB_PAGE_ID"):
        jobs.append(("facebook", lambda: facebook(days, errors)))
    else:
        skipped.append("Facebook account stats: no Page keys (publish <profile> connect meta).")
    if os.environ.get("IG_GRAPH_TOKEN") and os.environ.get("IG_GRAPH_USER_ID"):
        jobs.append(("instagram", lambda: instagram(days, errors, (have.get("instagram") or {}))))
    else:
        skipped.append("Instagram account stats: no Instagram keys for this business.")
    from . import youtube as Y
    if Y.available():
        jobs.append(("youtube", lambda: youtube(days, errors)))
    else:
        skipped.append("YouTube channel stats: no YouTube sign-in (python -m viral_scout perf auth youtube).")
    env = pack.read_env_file(core.settings(cfg)["env_file"])
    if env.get("THREADS_ACCESS_TOKEN") and env.get("THREADS_USER_ID"):
        jobs.append(("threads", lambda: threads(env, days, errors)))
    else:
        skipped.append("Threads account stats: Threads isn't connected (publish <profile> connect threads).")
    skipped.append("TikTok account stats: no organic stats API (posts are drafts finished by hand); export from "
                   "TikTok Studio and `perf import <profile> <file> --source tiktok`.")
    skipped.append("LinkedIn page stats: needs LinkedIn's Community Management API (our app is on the Development "
                   "tier); posts are made by hand from the bot.")
    for name, fn in jobs:
        try:
            rows = fn()
        except Exception as err:                       # one platform failing never stops the others
            errors.append(f"{name} account stats: {type(err).__name__}: {err}")
            continue
        if rows:
            save(path, name, rows)
            got[name] = len(rows)
    for plat, rows in ours(cfg, days).items():
        save(path, plat, rows)
    return got


def _sum(days_rows, metric, dates):
    vals = [days_rows.get(d, {}).get(metric) for d in dates]
    vals = [v for v in vals if isinstance(v, (int, float))]
    return sum(vals) if vals else None


def summary(path, days=30, today=None):
    """{platform: {daily: [{date, …}], last: {metric: total over `days`}, prev: {…the `days` before}, signals: [...]}}."""
    today = today or date.today()
    data = load(path, days * 2 + 2, today)
    out = {}
    for plat, rows in sorted(data.items()):
        cur = [str(today - timedelta(days=i)) for i in range(days, 0, -1)]
        prev = [str(today - timedelta(days=i)) for i in range(days * 2, days, -1)]
        metrics = sorted({m for r in rows.values() for m in r})
        last = {m: _sum(rows, m, cur) for m in metrics if m != "followers"}
        before = {m: _sum(rows, m, prev) for m in metrics if m != "followers"}
        fol = [(d, r["followers"]) for d, r in sorted(rows.items()) if "followers" in r]
        if fol:
            last["followers"] = fol[-1][1]
        daily = [{"date": d, **{m: rows.get(d, {}).get(m) for m in metrics}} for d in cur + [str(today)]]
        out[plat] = {"daily": daily, "last": {k: v for k, v in last.items() if v is not None},
                     "prev": {k: v for k, v in before.items() if v is not None},
                     "signals": signals(plat, rows, cur, last, before)}
    return out


def signals(plat, rows, cur, last, before):
    """Plain findings a person would check first: views trend, how many views stop (3 s), watch time per view,
    paid share, and views per post on days with one post vs more."""
    s = []
    v, pv = last.get("views"), before.get("views")
    if v is not None and pv:
        s.append(f"Views {v:.0f} in the last {len(cur)} days vs {pv:.0f} the {len(cur)} before ({(v - pv) / pv * 100:+.0f}%).")
    if v and last.get("views_paid") is not None:
        s.append(f"{last['views_paid'] / v * 100:.0f}% of views came from ads ({last['views_paid']:.0f} of {v:.0f}).")
    if v and last.get("video_views_3s") is not None:
        s.append(f"Only {last['video_views_3s'] / v * 100:.0f}% of views lasted 3 seconds ({last['video_views_3s']:.0f}).")
    if v and last.get("watch_time_s") is not None:
        s.append(f"Watch time {last['watch_time_s'] / 60:.0f} min: {last['watch_time_s'] / v:.1f} s per view.")
    week = cur[-7:]
    v7, p7 = _sum(rows, "views", week), _sum(rows, "views", cur[-14:-7])
    if v7 is not None and p7:
        s.append(f"Last 7 days: {v7:.0f} views vs {p7:.0f} the week before ({(v7 - p7) / p7 * 100:+.0f}%).")
    posted = "posts" if any("posts" in rows.get(d, {}) for d in cur) else "our_films"
    one, many = [], []
    for i, d in enumerate(cur[:-2]):                    # a post's views land over ~3 days: that day + the next two
        n = (rows.get(d) or {}).get(posted) or 0
        win = [_v for _v in ((rows.get(x) or {}).get("views_organic", (rows.get(x) or {}).get("views")) for x in cur[i:i + 3]) if _v is not None]
        if n and win:
            (one if n == 1 else many).append(sum(win) / n)
    if one and many:
        s.append(f"Organic views per post, 3 days after: {sum(one) / len(one):.0f} on 1-post days vs "
                 f"{sum(many) / len(many):.0f} on days with 2+ posts.")
    if last.get("engagements") is not None and v:
        s.append(f"Engagements {last['engagements']:.0f} ({last['engagements'] / v * 100:.1f}% of views); "
                 f"new follows {last.get('follows', 0):.0f}.")
    return s
