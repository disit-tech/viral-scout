"""Your own Facebook Page reels: Graph API video insights (official; your own Page only).

Needs FB_PAGE_TOKEN and FB_PAGE_ID: the business's posting keys (FACEBOOK_PAGE_TOKEN / FACEBOOK_PAGE_ID from
`publish <p> connect meta`) are mapped onto them by perf.run.own_keys. Views, watch time, reach and the retention
curve also need the `read_insights` permission on that sign-in; without it the reel is still recorded with its
length, likes, comments and shares, and the record says what's missing.

  GET /{page-id}/video_reels                      the Page's reels, newest first (length in seconds)
  GET /{video-id}/video_insights?metric=...       per reel (read_insights)
  GET /{post-id}?fields=shares,comments,likes     counts that need no insights permission
  GET /{post-id}/insights?metric=post_impressions_unique   reach (read_insights)

Reels metrics (checked Nov 2026, Graph API v26): blue_reels_play_count (plays started), fb_reels_replay_count,
post_video_avg_time_watched (ms), post_video_view_time (ms total), post_video_followers (follows from it),
post_video_retention_graph (share of viewers still watching at each point, 0–1).
The retention graph is NOT the app's curve: it's the share of 3-SECOND VIEWERS still watching (so it sits at 100% for
the first 3 s). Checked Dec 2026 against the app on one reel: graph × the app's 3-s share (16%) matched the app's curve
within ~1 point at every second. The API gives no 3-second views for reels (post_video_views errors out), so
past_3s() estimates that share from the average watch time, and to_plays() rescales the graph to "% of all plays",
the curve the app shows (estimate: 16.9% vs the app's 16% on that reel).
"""
import os

import requests

from .. import usage
from .schema import blank

API = "https://graph.facebook.com/" + os.environ.get("META_GRAPH_VERSION", "v26.0")
METRICS = ["blue_reels_play_count", "fb_reels_replay_count", "post_video_avg_time_watched", "post_video_view_time",
           "post_video_followers", "post_video_retention_graph"]
VIEWS = "Facebook Reels 'plays' (blue_reels_play_count): every time the reel starts playing, no minimum time."


def available():
    return bool(os.environ.get("FB_PAGE_TOKEN") and os.environ.get("FB_PAGE_ID"))


def _get(path, params, errors):
    usage.add("fb_insights_requests")
    try:
        r = requests.get(f"{API}/{path}", params={**params, "access_token": os.environ["FB_PAGE_TOKEN"]}, timeout=30)
        d = r.json()
    except (requests.RequestException, ValueError) as err:
        errors.append(f"facebook {path}: {err}")
        return None
    if "error" in d:
        return {"_error": d["error"].get("message", "error")}
    return d


def title_of(text):
    """First caption line that isn't the AI disclosure line."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    for ln in lines:
        if not ln.lower().startswith("ai voice"):
            return ln[:140]
    return (lines[0] if lines else "")[:140]


def retention(graph):
    """{"0": 1.0, "1": 0.93, …} (one bucket per equal slice of the video) → [[elapsed 0–1, watching 0–1, None]]."""
    if not isinstance(graph, dict) or len(graph) < 2:
        return None
    pts = sorted((int(k), v) for k, v in graph.items() if str(k).isdigit() and isinstance(v, (int, float)))
    n = pts[-1][0] or 1
    return [[round(i / n, 4), float(v), None] for i, v in pts]


SHORT_WATCH = 1.0      # seconds a viewer who leaves before 3 s watches on average (the app shows most go by 0:01)


def past_3s(curve, duration, avg_watch):
    """Share of plays (0–1) still watching at 3 s, from the average watch time and the 3-second viewers' curve:
    avg = (1 − p) × SHORT_WATCH + p × (seconds the curve's viewers watch). None when it can't be worked out."""
    if not curve or not duration or avg_watch is None or duration < 6:
        return None
    area = sum((x1 - x0) * duration * (y0 + y1) / 2 for (x0, y0, _), (x1, y1, _) in zip(curve, curve[1:]))
    if area <= SHORT_WATCH:
        return None
    return max(0.0, min(1.0, (avg_watch - SHORT_WATCH) / (area - SHORT_WATCH)))


def to_plays(curve, duration, p):
    """The 3-second viewers' curve → % of all plays, like the app: a straight line from 100% to p over the first 3 s
    (the API says nothing about those seconds), then p × the graph."""
    cut = 3 / duration
    return [[x, round(1 - (1 - p) * x / cut, 4) if x < cut else round(p * y, 4), rel] for x, y, rel in curve]


def reels(limit, errors):
    out, after = [], None
    while len(out) < limit:
        params = {"fields": "id,description,permalink_url,created_time,length,post_id,picture", "limit": min(25, limit)}
        if after:
            params["after"] = after
        d = _get(f"{os.environ['FB_PAGE_ID']}/video_reels", params, errors)
        if not d or "_error" in d:
            if d:
                errors.append(f"facebook reels: {d['_error']}")
            break
        out += d.get("data") or []
        after = ((d.get("paging") or {}).get("cursors") or {}).get("after")
        if not after or not (d.get("paging") or {}).get("next"):
            break
    return out[:limit]


def insights(video_id, errors):
    """One call per metric: a metric Meta rejects (permission, deprecation) doesn't lose the others.
    Returns (values, first error message or None)."""
    vals, err = {}, None
    for m in METRICS:
        d = _get(f"{video_id}/video_insights", {"metric": m}, errors)
        if d is None:
            continue
        if "_error" in d:
            err = err or d["_error"]
            if "read_insights" in d["_error"]:
                break                                   # same answer for every metric: stop asking
            continue
        for row in d.get("data") or []:
            v = (row.get("values") or [{}])[0].get("value")
            vals[row.get("name")] = v
    return vals, err


def pull(cfg, errors):
    pc = (cfg.get("perf") or {}).get("facebook") or {}
    records, no_insights = [], None
    for v in reels(pc.get("limit", 30), errors):
        vals, err = ({}, no_insights) if no_insights else insights(v["id"], errors)
        if err and "read_insights" in err:
            no_insights = err
        counts = {}
        if v.get("post_id"):
            pid = f"{os.environ['FB_PAGE_ID']}_{v['post_id']}" if "_" not in str(v["post_id"]) else v["post_id"]
            d = _get(pid, {"fields": "shares,comments.summary(true).limit(0),likes.summary(true).limit(0)"}, errors)
            if d and "_error" not in d:
                counts = {"shares": (d.get("shares") or {}).get("count", 0),
                          "comments": ((d.get("comments") or {}).get("summary") or {}).get("total_count"),
                          "likes": ((d.get("likes") or {}).get("summary") or {}).get("total_count")}
            if not no_insights:
                rd = _get(f"{pid}/insights", {"metric": "post_impressions_unique"}, errors)
                if rd and "_error" not in rd:
                    for row in rd.get("data") or []:
                        counts["reach"] = (row.get("values") or [{}])[0].get("value")
        link = v.get("permalink_url") or ""
        r = blank("facebook", "organic", v["id"], platform="facebook", title=title_of(v.get("description")),
                  url=("https://www.facebook.com" + link) if link.startswith("/") else link,
                  thumbnail=v.get("picture"), published=v.get("created_time"))
        ms = lambda k: vals[k] / 1000 if isinstance(vals.get(k), (int, float)) else None     # ms → s
        curve, avg = retention(vals.get("post_video_retention_graph")), ms("post_video_avg_time_watched")
        p = past_3s(curve, v.get("length"), avg)
        if p is not None:
            curve = to_plays(curve, v["length"], p)
        r.update(duration=v.get("length"), views=vals.get("blue_reels_play_count"), reach=counts.get("reach"),
                 likes=counts.get("likes"), comments=counts.get("comments"), shares=counts.get("shares"),
                 follows=vals.get("post_video_followers"), avg_watch_time=avg,
                 total_watch_time=ms("post_video_view_time"), retention=curve,
                 past_3s_est=round(p * 100, 1) if p is not None else None, view_definition=VIEWS)
        if p is not None:
            r["notes"].append(f"Retention: Meta's API curve counts only viewers past 3 s; it's rescaled to all plays "
                              f"with an estimated {p * 100:.0f}% past 3 s (from the avg watch time), like the app's curve.")
        if no_insights:
            r["notes"].append("No views, watch time, reach or retention: the Meta sign-in lacks read_insights "
                              "(add it to the login configuration, then `publish <profile> connect meta` again).")
        records.append(r)
    if no_insights and records:
        errors.append(f"facebook insights: {no_insights[:160]}")
    return records
