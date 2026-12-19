"""The profile's `studio:` and `video:` blocks, merged with neutral defaults.

Paths are already ${ENV}-expanded by config.load. Relative paths are resolved against the profile's folder.
"""
import copy
import re
from pathlib import Path

from .. import config

MODES = ("REAL", "VOICE+CARDS", "FILM", "TWIN")

DEFAULTS = {
    "owner": "",                      # fills [NAME] in scripts and the AI label line
    "language": "en",                 # WhisperX language code
    "modes": ["REAL", "FILM", "VOICE+CARDS"],   # TWIN (a paid avatar service) is off unless listed
    "script_dir": "",                 # where /studio-video writes scripts (vault)
    "footage_dir": "",                # raw recordings, voice samples, B-roll (outside the vault and git)
    "output_dir": "",                 # default: <footage_dir>/out, else data/video/<profile>
    "films_dir": "",                  # HyperFrames film folders; default: <footage_dir>/films
    "music_dir": "",                  # the owner's own licensed tracks (--music, off by default)
    "whisper_model": "",              # default: large-v3 on GPU, small(.en) on CPU
    "voice": {"reference": "", "cfg": 0.5, "exaggeration": 0.5, "seed": 1, "pause": 0.25},
    "brand_label": "",                # small label on top of every card; default: studio.brand in capitals
    "logo": "",                       # PNG/SVG shown instead of the dot next to the label
    "card_template": "",              # your own card.html (same placeholders as the built-in one)
    # Neutral fallback only. Each business's real colors and fonts come from its own site (video/brand.py,
    # studio.site_repo / site_url); the old default here was the solar site's night + glow palette, which made
    # every other business look like the solar brand.
    "colors": {
        "bg": "#14171c", "bg_deep": "#0b0d10", "bg_light": "#1e232a",
        "accent": "#ffffff", "text": "#f5f5f4", "muted": "#a3a8b0",
        "caption": "#ffffff", "caption_outline": "#101010",
        "brand_label": "",            # the card's brand label; default: accent
    },
    "fonts": {
        "display": "Segoe UI Black", "body": "Segoe UI", "caption": "Segoe UI Black",
        "files": [],                  # extra font files for cards: [{family, path, weight}]
        "dir": "",                    # folder with the caption font file (libass fontsdir); set by the brand layer
        "still_bold": "", "still_regular": "",   # .ttf files for stills; default: a system font
    },
    "vocabulary": {},                 # caption fixes: {regex: text} or a list of words whose spelling to keep
    "stat_units": [],                 # extra units that make a number a stat card ("kwh", "homes")
    "cta_card": {"big": "", "pill": "Link in bio", "triggers": ["link", "comment", "dm", "check"]},
    "ai_label": "AI voice.",             # last caption line; "{owner}" is replaced by the owner's name
}


def _merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def _path(v, base: Path):
    if not v:
        return None
    if "${" in str(v):                 # an env var that isn't set: treat as missing, never as a relative folder
        return None
    p = Path(str(v)).expanduser()
    return p if p.is_absolute() else (base / p)


def load(profile) -> dict:
    """Profile name, path or an already loaded cfg → resolved video settings."""
    cfg = profile if isinstance(profile, dict) else config.load(profile)
    base = Path(cfg.get("_path", config.PROFILES / "x.yaml")).parent
    studio = dict(cfg.get("studio") or {})
    from . import brand
    look = brand.layer(cfg)            # the business's site: colors + fonts (profile values still win)
    own = copy.deepcopy(cfg.get("video") or {})
    if isinstance(own.get("colors"), dict):   # "" in the dashboard = use the site's color
        own["colors"] = {k: c for k, c in own["colors"].items() if c not in ("", None)}
    v = _merge(_merge(copy.deepcopy(DEFAULTS), look), own)
    v["brand_source"] = (look and brand.source(cfg) or [None, None])[1]
    v["name"] = cfg.get("name", "profile")
    v["studio"] = studio
    v["brand"] = studio.get("brand") or v["name"]
    v["brand_label"] = v["brand_label"] or v["brand"].upper()
    cta = studio.get("cta") or {}
    v["cta_card"]["big"] = v["cta_card"].get("big") or cta.get("text") or "Link in bio"
    v["modes"] = [str(m).upper().replace(" ", "") for m in v["modes"] or []]
    for k in ("script_dir", "footage_dir", "output_dir", "films_dir", "music_dir", "logo", "card_template"):
        v[k] = _path(v[k], base)
    v["voice"]["reference"] = _path(v["voice"].get("reference"), base)
    for k in ("still_bold", "still_regular", "dir"):
        v["fonts"][k] = _path(v["fonts"].get(k), base)
    v["fonts"]["files"] = [dict(f, path=_path(f.get("path"), base)) for f in v["fonts"].get("files") or []]
    if not v["output_dir"]:
        v["output_dir"] = (v["footage_dir"] / "out") if v["footage_dir"] else config.ROOT / "data" / "video" / v["name"]
    if not v["films_dir"]:
        v["films_dir"] = (v["footage_dir"] / "films") if v["footage_dir"] else v["output_dir"] / "films"
    v["ai_label"] = v["ai_label"].replace("{owner}", v["owner"] or v["brand"])
    return v


def allowed(v: dict, mode: str) -> bool:
    return mode.upper().replace(" ", "") in v["modes"]


def vocabulary(v: dict) -> dict:
    """{regex: replacement}. A list entry "CityPower" becomes {r"\\bcitypower\\b": "CityPower"} (case and spelling kept)."""
    voc = v.get("vocabulary") or {}
    if isinstance(voc, dict):
        return {str(k): str(x) for k, x in voc.items()}
    return {rf"\b{re.escape(str(w))}\b": str(w) for w in voc}


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError(f"not a hex color: #{h}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def ass_color(h: str) -> str:
    """#rrggbb → ASS &H00BBGGRR."""
    r, g, b = hex_rgb(h)
    return f"&H00{b:02X}{g:02X}{r:02X}"
