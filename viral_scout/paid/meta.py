"""Meta Marketing API for the Paid ads page: the account, its campaigns with budgets, this month's spend and results,
and the three changes the dashboard makes (pause, resume, daily budget).

Token: META_ADS_TOKEN (a system user token). Reading needs `ads_read`; pause / resume / budget need
`ads_management`. Budgets come back in the account currency's minor units (cents for USD).

  GET  /act_{id}?fields=name,currency,account_status,amount_spent,spend_cap
  GET  /act_{id}/campaigns?fields=id,name,status,effective_status,objective,daily_budget,lifetime_budget,budget_remaining,...
  GET  /act_{id}/adsets?fields=campaign_id,effective_status,daily_budget,lifetime_budget,budget_remaining  (ad-set budgets)
  GET  /act_{id}/insights?level=campaign&date_preset=this_month&fields=campaign_id,spend,impressions,clicks,...,actions
  GET  /act_{id}/ads?fields=id,name,campaign_id,effective_status,creative{thumbnail_url,image_url,title,body}  (per-ad detail)
  GET  /act_{id}/insights?level=ad&date_preset=this_month&fields=ad_id,spend,impressions,reach,frequency,...,actions
  POST /{campaign_id}  status=ACTIVE|PAUSED   ·   daily_budget=<cents>
"""
import json
import os

import requests

from .. import usage
from ..perf.meta_ads import ACTIONS, action

API = "https://graph.facebook.com/v26.0"
RESULTS = {"leads": ACTIONS["leads"], "sales": ACTIONS["purchases"], "traffic": ["link_click"],
           "messages": ["onsite_conversion.messaging_conversation_started_7d"], "calls": ["click_to_call_native_call_placed"]}


# Effective statuses that are switched on and spend (or start spending on their own): a new or edited ad is "in process"
# or "pending review" for hours while it already delivers. Counting only ACTIVE showed it paused, offered "Resume" and
# left its budget out of the cap projection.
ON = {"ACTIVE", "IN_PROCESS", "PENDING_REVIEW", "PREAPPROVED", "WITH_ISSUES"}


def _on(o):
    return o.get("effective_status") in ON


def available():
    return bool(os.environ.get("META_ADS_TOKEN"))


def _act(a):
    return a if a.startswith("act_") else f"act_{a}"


def _call(method, path, params):
    usage.add("meta_ads_requests")
    r = requests.request(method, f"{API}/{path}", timeout=60,
                         **({"params": params} if method == "GET" else {"data": params}),
                         headers={"Authorization": f"Bearer {os.environ['META_ADS_TOKEN']}"})
    try:
        d = r.json()
    except ValueError:
        raise RuntimeError(f"Meta {path}: HTTP {r.status_code}") from None
    if isinstance(d, dict) and "error" in d:
        raise RuntimeError(f"Meta {path}: {d['error'].get('message', 'error')}")
    return d


def _all(path, params, pages=10):
    out, after = [], None
    for _ in range(pages):
        d = _call("GET", path, {**params, "limit": 200, **({"after": after} if after else {})})
        out += d.get("data") or []
        after = ((d.get("paging") or {}).get("cursors") or {}).get("after")
        if not (d.get("paging") or {}).get("next"):
            break
    return out


def _money(v):
    try:
        return round(float(v) / 100, 2)
    except (TypeError, ValueError):
        return None


def _num(v, cast=float):
    try:
        return cast(float(v))
    except (TypeError, ValueError):
        return None


def _ads(act, results_types):
    """Per-ad detail for the dashboard's campaign drill-down: creative + this month's numbers, grouped by campaign.
    Best effort: a failure here leaves the campaign rows without ads instead of failing the pull."""
    ads = _all(f"{act}/ads", {"fields": "id,name,campaign_id,effective_status,created_time,"
                                        "creative{thumbnail_url,image_url,title,body,effective_object_story_id,"
                                        "instagram_permalink_url}"})
    ins = _all(f"{act}/insights", {"level": "ad", "date_preset": "this_month",
                                   "fields": "ad_id,spend,impressions,reach,frequency,clicks,inline_link_clicks,"
                                             "ctr,cpc,cpm,actions"})
    by_ins = {i["ad_id"]: i for i in ins}
    try:                                 # all-time totals per ad, for the ad history (paid/history.py)
        life = {i["ad_id"]: i for i in _all(f"{act}/insights", {"level": "ad", "date_preset": "maximum",
                                                                "fields": "ad_id,spend,impressions,inline_link_clicks,actions"})}
    except Exception:  # noqa: BLE001 (the history just keeps its last totals)
        life = {}
    acc = act.removeprefix("act_")
    out = {}
    for a in ads:
        i, cr = by_ins.get(a["id"], {}), a.get("creative") or {}
        spend = round(_num(i.get("spend")) or 0.0, 2)
        res = action(i.get("actions"), results_types)
        link = _num(i.get("inline_link_clicks"), int) or 0
        out.setdefault(a.get("campaign_id"), []).append({
            "id": a["id"], "name": a.get("name", ""), "status": a.get("effective_status"),
            "running": _on(a),
            "image": cr.get("image_url") or cr.get("thumbnail_url"), "title": cr.get("title"), "body": cr.get("body"),
            "spend": spend, "impressions": _num(i.get("impressions"), int) or 0, "reach": _num(i.get("reach"), int) or 0,
            "frequency": round(_num(i.get("frequency")) or 0, 2), "link_clicks": link,
            "ctr": round(_num(i.get("ctr")) or 0, 2), "cpc": round(_num(i.get("cpc")) or 0, 2) or None,
            "cpm": round(_num(i.get("cpm")) or 0, 2) or None,
            "landing_page_views": action(i.get("actions"), ACTIONS["landing_page_views"]),
            "results": res, "cost_per_result": round(spend / res, 2) if res else None,
            "manage_url": f"https://adsmanager.facebook.com/adsmanager/manage/ads?act={acc}&selected_ad_ids={a['id']}",
            "facebook_url": f"https://www.facebook.com/{cr['effective_object_story_id']}" if cr.get("effective_object_story_id") else None,
            "instagram_url": cr.get("instagram_permalink_url"),
            "created": a.get("created_time"),
            "lifetime": _life(life.get(a["id"]), results_types),
        })
    for rows in out.values():
        rows.sort(key=lambda r: (not r["running"], -r["spend"], -r["impressions"]))
    return out


def _life(i, results_types):
    """All-time totals of one ad (None when Meta returned none)."""
    if not i:
        return None
    spend = round(_num(i.get("spend")) or 0.0, 2)
    res = action(i.get("actions"), results_types)
    return {"spend": spend, "impressions": _num(i.get("impressions"), int) or 0,
            "link_clicks": _num(i.get("inline_link_clicks"), int) or 0,
            "landing_page_views": action(i.get("actions"), ACTIONS["landing_page_views"]), "results": res}


GONE = json.dumps([{"field": "effective_status", "operator": "IN", "value": ["DELETED", "ARCHIVED"]}])


def _gone_ads(act, results_types):
    """Deleted and archived ads with their all-time totals: the campaign view leaves them out, the ad history keeps them."""
    ads = _all(f"{act}/ads", {"fields": "id,name,campaign_id,campaign{name},effective_status,created_time,"
                                        "creative{thumbnail_url,image_url,title,body}", "filtering": GONE})
    if not ads:
        return []
    life = {i["ad_id"]: i for i in _all(f"{act}/insights", {
        "level": "ad", "date_preset": "maximum", "fields": "ad_id,spend,impressions,inline_link_clicks,actions",
        "filtering": json.dumps([{"field": "ad.effective_status", "operator": "IN", "value": ["DELETED", "ARCHIVED"]}])})}
    return [{"id": a["id"], "name": a.get("name", ""), "status": a.get("effective_status"), "running": False,
             "campaign_id": a.get("campaign_id"), "campaign": (a.get("campaign") or {}).get("name"),
             "image": (a.get("creative") or {}).get("image_url") or (a.get("creative") or {}).get("thumbnail_url"),
             "title": (a.get("creative") or {}).get("title"), "body": (a.get("creative") or {}).get("body"),
             "created": a.get("created_time"), "lifetime": _life(life.get(a["id"]), results_types)} for a in ads]


def pull(account, goal="leads"):
    act = _act(account)
    info = _call("GET", act, {"fields": "name,currency,account_status,amount_spent,spend_cap"})
    camps = _all(f"{act}/campaigns", {"fields": "id,name,status,effective_status,objective,daily_budget,lifetime_budget,"
                                                "budget_remaining,start_time,stop_time,created_time"})
    sets = _all(f"{act}/adsets", {"fields": "campaign_id,effective_status,daily_budget,lifetime_budget,budget_remaining,"
                                            "targeting{custom_audiences}"})
    ins = _all(f"{act}/insights", {"level": "campaign", "date_preset": "this_month",
                                   "fields": "campaign_id,spend,impressions,reach,clicks,inline_link_clicks,actions"})
    by_ins = {i["campaign_id"]: i for i in ins}
    set_budget = {}
    warm = {s["campaign_id"] for s in sets if (s.get("targeting") or {}).get("custom_audiences")}   # retargeting
    for s in sets:                       # ad-set budgets (no campaign budget): count the running ones
        if not _on(s):
            continue
        b = set_budget.setdefault(s["campaign_id"], {"daily": 0.0, "remaining": 0.0})
        b["daily"] += _money(s.get("daily_budget")) or 0
        if not s.get("daily_budget"):
            b["remaining"] += _money(s.get("budget_remaining")) or 0
    results_types = RESULTS.get(goal, ACTIONS["leads"])
    rows = []
    for c in camps:
        i = by_ins.get(c["id"], {})
        spend = float(i.get("spend") or 0)
        res = action(i.get("actions"), results_types)
        sb = set_budget.get(c["id"], {})
        daily = _money(c.get("daily_budget")) or (sb.get("daily") or None)
        remaining = None if daily else (_money(c.get("budget_remaining")) if c.get("lifetime_budget") else sb.get("remaining") or None)
        rows.append({
            "id": c["id"], "name": c.get("name", ""), "status": c.get("effective_status") or c.get("status"),
            "running": _on(c), "objective": c.get("objective"), "warm": c["id"] in warm,
            "daily_budget": daily, "budget_remaining": remaining, "budget_level": "campaign" if c.get("daily_budget") or c.get("lifetime_budget") else "ad set",
            "start": c.get("start_time"), "stop": c.get("stop_time"), "created": c.get("created_time"),
            "month_spend": round(spend, 2), "impressions": int(float(i.get("impressions") or 0)),
            "clicks": int(float(i.get("inline_link_clicks") or i.get("clicks") or 0)),
            "landing_page_views": action(i.get("actions"), ACTIONS["landing_page_views"]),
            "results": res, "cost_per_result": round(spend / res, 2) if res else None,
        })
    try:
        per_ad = _ads(act, results_types)
    except RuntimeError as err:
        per_ad, ads_note = {}, f"per-ad detail unavailable: {err}"
    else:
        ads_note = None
    for r in rows:
        r["ads"] = per_ad.get(r["id"], [])
    try:
        gone = _gone_ads(act, results_types)
    except RuntimeError:
        gone = []
    rows.sort(key=lambda r: (not r["running"], -(r["month_spend"] or 0)))
    return {"ads_note": ads_note,"ok": True, "account": act, "name": info.get("name"), "currency": info.get("currency"),
            "account_status": info.get("account_status"), "month_spend": round(sum(r["month_spend"] for r in rows), 2),
            "result_label": goal, "campaigns": rows, "gone_ads": gone,
            "manage_url": f"https://adsmanager.facebook.com/adsmanager/manage/campaigns?act={act.removeprefix('act_')}"}


def set_status(account, campaign_id, active):
    return _call("POST", str(campaign_id), {"status": "ACTIVE" if active else "PAUSED"})


def set_daily_budget(account, campaign_id, usd):
    return _call("POST", str(campaign_id), {"daily_budget": str(int(round(usd * 100)))})
