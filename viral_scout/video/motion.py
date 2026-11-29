"""Motion cards: every card in a voice-mode video as an animated clip instead of a still (owner, 2026-11-29: "static
cards are boring").

Timing is decided here, drawing in node/motion-card.html: plan_card() works out when each part of a card appears from
the spoken word times (a headline word when it is said, a stat counter landing on its number, a list item on its first
spoken word, the CTA pill on its trigger word). render() turns the plans into 1080×1920 30 fps clips with
node/render-motion.mjs (Playwright frame by frame, motion blur from sub-frames, the same encode as the other clips).
Clips are cached in <job>/work/motion/ by a hash of their plan, so a second render only redoes what changed."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from . import cards, deps

TEMPLATE = deps.NODE_DIR / "motion-card.html"
ENGINE = deps.NODE_DIR / "motion" / "engine.js"
RENDERER = deps.NODE_DIR / "render-motion.mjs"
SUBFRAMES = 4          # motion blur: frames rendered per output frame
LEAD = 0.06            # a word appears this much before it is spoken
END_PAD = 0.3          # nothing new starts in the last 0.3 s of a clip
SETTLED = -0.5         # hook card: reveals start this far before frame 0, so frame 0 is crisp
FIRST_BY = 0.25        # the first word or item of a card is on screen by then, even when it is said later
STOP = {"the", "and", "for", "you", "your", "with", "that", "this", "are", "was", "but", "not", "can", "its", "it's",
        "our", "from", "have", "has", "all", "any", "one", "get", "got", "how", "what", "when", "who", "why"}


def norm(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(w).lower())


def tokens(big: str) -> list[dict]:
    """'Panels alone switch *off*' → [{t: 'Panels', em: False}, ..., {t: 'off', em: True}]. *two words* marks both."""
    out, em = [], False
    for part in re.split(r"(\*)", str(big or "")):
        if part == "*":
            em = not em
            continue
        out += [{"t": w, "em": em} for w in part.split()]
    return out


def _find(words: list[dict], word: str, start: int) -> int:
    """Index of the first spoken word from `start` on that matches `word` (exact, or one is a prefix of the other:
    "panel" / "panels", "can't" / "cant"); -1 when it isn't said."""
    n = norm(word)
    if not n:
        return -1
    for j in range(start, len(words)):
        s = norm(words[j]["w"])
        if s and (s == n or (min(len(s), len(n)) >= 3 and (s.startswith(n) or n.startswith(s)))):
            return j
    return -1


def _clamp(at: float, T: float) -> float:
    return round(max(0.0, min(at, T - END_PAD)), 3)



def sync(items: list[str], words: list[dict], T: float, first: bool = False, after: float = 0.1,
         step: float = 0.12) -> list[float]:
    """When each of `items` (words or phrases) appears: when it is spoken (its first significant word), else `step`
    after the one before. Always in order. first=True (the hook card): everything is up at frame 0, quickly staggered."""
    if first:  # already settled at frame 0 (the hook frame is also the thumbnail)
        return [round(SETTLED + i * 0.04, 3) for i in range(len(items))]
    out, cur, prev = [], 0, after - step
    for it in items:
        ws = [w for w in str(it).split() if norm(w)]
        key = next((w for w in ws if len(norm(w)) >= 3 and norm(w) not in STOP), ws[0] if ws else "")
        j = _find(words, key, cur)
        if j >= 0:
            at, cur = words[j]["s"] - LEAD, j + 1
        else:
            at = prev + step
        if not out:
            at = min(at, FIRST_BY)     # the card never sits empty: its first word is up by FIRST_BY
        at = max(at, prev + 0.05)
        out.append(_clamp(at, T))
        prev = out[-1]
    return out


def number(big: str) -> dict | None:
    """'20 ft' → {prefix: '', value: 20, decimals: 0, comma: False, suffix: ' ft'}; '~100' → prefix '~'; None when the
    text has no number (the stat card then reveals its words like a headline)."""
    m = re.match(r"^(.*?)(\d[\d,]*(?:\.\d+)?)(.*)$", str(big or "").replace("*", ""))
    if not m:
        return None
    raw = m.group(2)
    dec = len(raw.split(".")[1]) if "." in raw else 0
    return {"prefix": m.group(1), "value": float(raw.replace(",", "")), "decimals": dec, "comma": "," in raw,
            "suffix": m.group(3)}


def _number_time(words: list[dict], num: dict) -> float | None:
    digits = norm(f"{num['value']:.{num['decimals']}f}").replace(".", "")
    for w in words:
        if norm(w["w"]).replace(".", "") == digits:
            return w["e"]
    return None


def plan_card(card: dict, words: list[dict], T: float, first: bool = False, triggers=()) -> dict:
    """The timing plan of one animated card. words: [{w, s, e}] in clip time (0 = the card's first frame)."""
    kind = card.get("kind") or "headline"
    p = {"kind": kind, "T": round(T, 3), "kicker": card.get("kicker") or "", "small": card.get("small") or "",
         "source": card.get("source") or "", "kicker_at": SETTLED if first else 0.05}
    end = 0.0
    if kind == "list":
        items = [str(i) for i in card.get("items") or []]
        ats = sync(items, words, T, first, after=0.15, step=max(0.18, min(0.5, 0.6 * T / max(1, len(items)))))
        p["items"] = [{"t": i, "at": a} for i, a in zip(items, ats)]
        end = ats[-1] if ats else 0.3
    elif kind == "stat" and number(card.get("big")):
        num = number(card["big"])
        heard = _number_time(words, num)
        land = SETTLED if first else _clamp(heard if heard is not None else min(1.0, 0.35 * T), T)
        p["num"] = dict(num, start=round(land - 0.9 if first else max(0.05, land - 0.9), 3), land=land)
        end = land
    else:
        toks = tokens(card.get("big"))
        ats = sync([x["t"] for x in toks], words, T, first)
        hits = sync([x["t"] for x in toks], words, T) if first else ats   # key-word pop + underline: when spoken
        p["tokens"] = [dict(x, at=a, hit=h) for x, a, h in zip(toks, ats, hits)]
        end = ats[-1] if ats else 0.2
    if p["small"]:
        p["small_at"] = sync([p["small"]], words, T, first, after=end + 0.25)[0] if not first else SETTLED
        if not first:
            p["small_at"] = _clamp(max(p["small_at"], end + 0.15), T)
    if kind == "cta":
        trig = [norm(t) for t in triggers] + ["link", "bio", "comment", "dm"]
        heard = next((w["s"] for w in words if norm(w["w"]) in trig and w["s"] >= end - 0.2), None)
        pill = _clamp(max(end + 0.25, heard - LEAD if heard is not None else 0.45 * T), T)
        p["pill"], p["pill_at"] = card.get("pill") or "Link in bio", pill
        p["click_at"] = _clamp(pill + 0.45, T)
        end = pill
    if p["source"]:
        p["source_at"] = SETTLED if first else _clamp(end + 0.35, T)
    return p


def windows(edit: dict) -> list[tuple[dict, float, float]]:
    """(visual, start, end) on the video timeline, the same split render() uses for the clips."""
    lines, vs, total = edit["lines"], edit["visuals"], edit["duration"]
    out = []
    for n, x in enumerate(vs):
        start = 0.0 if n == 0 else lines[x["lines"][0]]["t0"]
        end = total if n + 1 == len(vs) else lines[vs[n + 1]["lines"][0]]["t0"]
        out.append((x, start, end))
    return out


def local_words(edit: dict, x: dict, start: float, end: float) -> list[dict]:
    keep = set(x["lines"])
    return [{"w": w["w"], "s": round(w["s"] - start, 3), "e": round(w["e"] - start, 3)}
            for w in edit["words"] if w.get("line") in keep and start - 0.05 <= w["s"] < end]


def plans(v: dict, edit: dict) -> list[dict]:
    """[{id, T, plan}] for every visual without B-roll."""
    triggers = (v.get("cta_card") or {}).get("triggers") or []
    out = []
    for n, (x, start, end) in enumerate(windows(edit)):
        if x.get("broll"):
            continue
        T = end - start
        out.append({"id": x["id"], "T": round(T, 3),
                    "plan": plan_card(x["card"], local_words(edit, x, start, end), T, first=n == 0, triggers=triggers)})
    return out


def page(v: dict, work: Path) -> Path:
    """The filled template (brand colors, fonts, label) with the engine inlined."""
    html = cards.fill(TEMPLATE.read_text(encoding="utf-8"), cards.values(v))
    html = html.replace("/*MOTION_ENGINE*/", ENGINE.read_text(encoding="utf-8"))
    out = work / "motion-card.html"
    out.write_text(html, encoding="utf-8")
    return out


def render(v: dict, edit: dict, work: Path, subframes: int = SUBFRAMES, log=print) -> dict[str, Path]:
    """Renders (or reuses) one clip per card. Returns {visual id: clip path}."""
    deps.require("node")
    deps.require("ffmpeg")
    deps.node_package("playwright", required=True)
    mdir = work / "motion"
    mdir.mkdir(parents=True, exist_ok=True)
    pg = page(v, work)
    page_hash = hashlib.sha1(pg.read_bytes()).hexdigest()
    todo, out = [], {}
    for c in plans(v, edit):
        key = hashlib.sha1(json.dumps([c, page_hash, subframes], sort_keys=True).encode()).hexdigest()[:10]
        clip = mdir / f"{c['id']}-{key}.mp4"
        for old in mdir.glob(f"{c['id']}-*.mp4"):
            if old != clip:
                old.unlink()
        out[c["id"]] = clip
        if not clip.exists():
            todo.append(dict(c, out=str(clip)))
    if todo:
        log(f"      motion cards: rendering {len(todo)} of {len(out)} ({sum(c['T'] for c in todo):.0f}s of video)")
        spec = work / "motion.json"
        spec.write_text(json.dumps(todo, ensure_ascii=False), encoding="utf-8")
        p = subprocess.run(["node", str(RENDERER), str(pg), str(spec), str(subframes)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=deps.NODE_DIR)
        if p.returncode != 0:
            hint = " (missing browser? run `npx playwright install chromium` in viral_scout/video/node)" \
                if "Executable doesn't exist" in p.stderr else ""
            raise SystemExit(f"motion card render failed{hint}:\n{p.stderr[-2000:]}")
    else:
        log(f"      motion cards: all {len(out)} reused from work/motion")
    return out
