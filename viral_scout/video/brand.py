"""The business's own look, read from its website: colors and fonts for every card, caption, still, 3D film overlay
and ad creative, so nothing goes out in another business's palette.

Source, first found: `studio.site_repo` (the site's code: CSS custom properties, Tailwind theme, `next/font/google`
imports, Google Fonts links), else `studio.site_url` or the domain of `studio.cta.link` (the public home page and its
stylesheets). The result is cached in data/brand/<profile>/brand.json with the font files (Google Fonts, static
instances made with fontTools) next to it. The cache is rebuilt when a source file changes; a site that can't be read
is retried after a day. `video <profile> brand [--refresh]` shows it.

Precedence (video/settings.py): built-in neutral defaults < this brand layer < the profile's explicit video.colors /
video.fonts. Set `video.brand: off` to skip it.
"""
import colorsys
import json
import math
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .. import config

VERSION = 2
RETRY_FAILED = 24 * 3600
SKIP = {"node_modules", ".next", "out", "dist", "build", ".git", ".vercel", "coverage", "generated", ".turbo"}
STATUS = re.compile(r"success|error|danger|warn|info|valid|focus|ring|shadow|overlay|scrim|selection", re.I)
BG_HINT = re.compile(r"navy|night|primary|brand|dark|deep|base|bg|background|surface|midnight|slate|charcoal", re.I)
INK_HINT = re.compile(r"\bink|text|fg|foreground", re.I)
ACCENT_HINT = re.compile(r"accent|brand|primary|cta|highlight|glow|rust|orange|amber|gold|yellow|red|lime|teal|cyan|blue|green|pink|purple|violet", re.I)
WEIGHTS = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold",
           700: "Bold", 800: "ExtraBold", 900: "Black"}
UA = "viral-scout-brand/1.0"


# ── color math ───────────────────────────────────────────────────────────────────────────────────────────────
def _rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h[:3])
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def _hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c * 255))):02x}" for c in rgb)


def lum(h: str) -> float:
    def ch(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def sat(h: str) -> float:
    return colorsys.rgb_to_hsv(*_rgb(h))[1]


def mix(a: str, b: str, t: float) -> str:
    """t=0 → a, t=1 → b."""
    return _hex(tuple(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def _readable(color: str, bg: str, need: float = 3.0) -> str:
    """The same hue, lightened until it reads on bg (an orange too dark for a navy card)."""
    c, t = color, 0.0
    while contrast(c, bg) < need and t < 0.9:
        t += 0.05
        c = mix(color, "#ffffff", t)
    return c


# ── reading the site ─────────────────────────────────────────────────────────────────────────────────────────
HEX = r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b"
CSS_VAR = re.compile(r"(--[\w-]+)\s*:\s*(" + HEX + r")")
TW_KEY = re.compile(r"['\"]?([\w-]+)['\"]?\s*:\s*['\"](" + HEX + r")['\"]")
NEXT_IMPORT = re.compile(r"import\s*\{([^}]+)\}\s*from\s*['\"]next/font/google['\"]")
NEXT_CALL = re.compile(r"(?:const|let|var)\s+(\w+)\s*=\s*(\w+)\s*\(\s*\{(.*?)\}\s*\)", re.S)
GF_LINK = re.compile(r"fonts\.googleapis\.com/css2?\?([^\"')\s>]+)")
FONT_FACE = re.compile(r"@font-face\s*\{[^}]*?font-family\s*:\s*['\"]?([^;'\"}]+)", re.I)
FONT_VAR = re.compile(r"--font-(display|head|heading|title|serif|sans|body|text|base)\s*:\s*([^;]+);", re.I)


def _files(repo: Path) -> list[Path]:
    out = []
    stack = [repo]
    while stack:
        d = stack.pop()
        try:
            entries = list(d.iterdir())
        except OSError:
            continue
        for p in entries:
            if p.is_dir():
                if p.name not in SKIP and not p.name.startswith("."):
                    stack.append(p)
            elif p.suffix in (".css", ".scss", ".tsx", ".jsx", ".ts", ".js", ".mjs", ".html", ".astro", ".vue", ".svelte"):
                if p.stat().st_size < 600_000:
                    out.append(p)
    return out


def _from_texts(css: str, code: str, usage_text: str) -> dict:
    colors: dict[str, dict] = {}

    def add(name, hx, where):
        hx = hx.lower()
        if len(hx) == 4:
            hx = "#" + "".join(c * 2 for c in hx[1:])
        key = name.lstrip("-").removeprefix("color-")
        if key not in colors:
            colors[key] = {"name": key, "hex": hx, "from": where}

    for m in CSS_VAR.finditer(css):
        add(m.group(1), m.group(2), "css")
    for m in re.finditer(r"colors\s*:\s*\{(.*?)\n\s*\}", code, re.S):          # Tailwind v3 theme
        for k in TW_KEY.finditer(m.group(1)):
            add(k.group(1), k.group(2), "tailwind")
    for c in colors.values():                                                    # how much the site uses each token
        n = re.escape(c["name"])
        c["uses"] = len(re.findall(rf"(?<![\w-]){n}(?![\w-])", usage_text))

    fonts: dict[str, dict] = {}           # css variable or role → family
    imported = set()
    for m in NEXT_IMPORT.finditer(code):
        imported |= {x.strip().split(" as ")[0] for x in m.group(1).split(",") if x.strip()}
    for m in NEXT_CALL.finditer(code):
        const, fn, body = m.groups()
        if fn not in imported:
            continue
        var = re.search(r"variable\s*:\s*['\"](--[\w-]+)['\"]", body)
        w = [int(x) for x in re.findall(r"['\"](\d00)['\"]", body)]
        fonts[var.group(1) if var else const] = {"family": fn.replace("_", " "), "weights": w, "const": const}
    google = []
    for m in GF_LINK.finditer(css + code):
        q = urllib.parse.parse_qs(urllib.parse.unquote(m.group(1).replace("&amp;", "&")))
        google += [f.split(":")[0].replace("+", " ") for f in q.get("family", [])]
    faces = [re.sub(r"^__|_[0-9a-f]{5,}$|\s*Fallback$", "", f.strip()).replace("_", " ")
             for f in FONT_FACE.findall(css)]
    roles = {}
    for m in FONT_VAR.finditer(css):
        role = "display" if m.group(1).lower() in ("display", "head", "heading", "title", "serif") else "body"
        for var in re.findall(r"var\((--[\w-]+)\)", m.group(2)):
            if var in fonts:
                roles.setdefault(role, fonts[var]["family"])
        if role not in roles:
            first = m.group(2).split(",")[0].strip().strip("'\"")
            if first and not first.startswith("var(") and first.lower() not in ("system-ui", "sans-serif", "serif"):
                roles[role] = first
    families = [f["family"] for f in fonts.values()] + google + faces
    families = list(dict.fromkeys(f for f in families if f and not f.lower().startswith(("geist mono", "font awesome"))))
    for f in fonts.values():          # `const display = Bricolage_Grotesque(...)`
        if re.search(r"display|head|title", f["const"], re.I):
            roles.setdefault("display", f["family"])
    plain = re.compile(r"^(inter|roboto|open sans|lato|source sans|noto sans|arial|helvetica)", re.I)
    if "display" not in roles and families:
        roles["display"] = next((f for f in families if not plain.match(f)), families[0])
    if "body" not in roles and families:
        roles["body"] = next((f for f in families if f != roles.get("display")), roles["display"])
    return {"colors": sorted(colors.values(), key=lambda c: -c["uses"]), "fonts": roles, "families": families}


def _rank(repo: Path, p: Path) -> tuple:
    """The site's own theme first (globals.css, theme/tokens files, app/ and src/), side folders (print designs,
    tools, admin) last: the first definition of a token wins."""
    rel = p.relative_to(repo).parts
    main = p.name.lower() in ("globals.css", "global.css", "theme.css", "tokens.css", "variables.css", "index.css")
    side = any(x.lower() in ("tools", "scripts", "admin", "print", "designs", "docs", "test", "tests", "emails")
               for x in rel[:-1])
    return (not main, side, rel[0] not in ("app", "src", "styles"), len(rel), str(p))


def read_repo(repo: Path) -> dict:
    files = sorted(_files(repo), key=lambda p: _rank(repo, p))
    css = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in files if p.suffix in (".css", ".scss"))
    code_files = [p for p in files if p.suffix not in (".css", ".scss")]
    texts = {p: p.read_text(encoding="utf-8", errors="replace") for p in code_files}
    code = "\n".join(t for p, t in texts.items()
                     if "next/font" in t or "fonts.googleapis" in t or p.name.startswith("tailwind.config"))
    usage = css + "\n" + "\n".join(texts.values())
    found = _from_texts(css, code, usage)
    found["source"] = str(repo)
    found["watch"] = sorted(str(p) for p in files if p.suffix in (".css", ".scss")) + \
        sorted(str(p) for p, t in texts.items() if "next/font" in t or p.name.startswith("tailwind.config"))
    return found


def _get(url: str, timeout=20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(3_000_000).decode("utf-8", errors="replace")


def read_url(url: str) -> dict:
    html = _get(url)
    sheets = re.findall(r"<link[^>]+rel=['\"]?stylesheet['\"]?[^>]*href=['\"]([^'\"]+)", html, re.I)
    sheets += re.findall(r"<link[^>]+href=['\"]([^'\"]+\.css[^'\"]*)['\"][^>]*rel=['\"]?stylesheet", html, re.I)
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I))
    for href in list(dict.fromkeys(sheets))[:8]:
        full = urllib.parse.urljoin(url, href)
        if "fonts.googleapis" in full:
            css += f"\n/* {full} */"
            continue
        try:
            css += "\n" + _get(full)
        except Exception:
            pass
    found = _from_texts(css, html, css + html)
    found["source"] = url
    found["watch"] = []
    return found


# ── roles ────────────────────────────────────────────────────────────────────────────────────────────────────
def palette(colors: list[dict]) -> dict:
    """Site tokens → the video roles. A token's weight is how often the site uses it."""
    cs = [c for c in colors if not STATUS.search(c["name"])]
    if not cs:
        return {}
    w = lambda c: math.log1p(c.get("uses", 0))
    darks = [c for c in cs if lum(c["hex"]) < 0.07]
    lights = [c for c in cs if lum(c["hex"]) > 0.75]
    bg = max(darks, key=lambda c: (2 if BG_HINT.search(c["name"]) and not INK_HINT.search(c["name"]) else 0)
             + 1.5 * sat(c["hex"]) + 0.3 * w(c)) if darks else None
    bg_hex = bg["hex"] if bg else "#111418"
    accents = [c for c in cs if sat(c["hex"]) >= 0.45 and lum(c["hex"]) >= 0.07]
    accent = max(accents, key=lambda c: w(c) + (1 if ACCENT_HINT.search(c["name"]) else 0)) if accents else None
    acc_hex = accent["hex"] if accent else "#ffffff"
    text = max(lights, key=lambda c: w(c) + lum(c["hex"]))["hex"] if lights else "#ffffff"
    fam = re.sub(r"[-_]?\d+$", "", bg["name"]) if bg else ""
    same = sorted((c for c in darks if fam and re.sub(r"[-_]?\d+$", "", c["name"]) == fam), key=lambda c: lum(c["hex"]))
    deeper = [c["hex"] for c in same if lum(c["hex"]) < lum(bg_hex)]
    lighter = [c["hex"] for c in same if lum(c["hex"]) > lum(bg_hex)]
    out = {
        "bg": bg_hex,
        "bg_deep": deeper[-1] if deeper else mix(bg_hex, "#000000", 0.35),
        "bg_light": lighter[0] if lighter else mix(bg_hex, "#ffffff", 0.07),
        "accent": _readable(acc_hex, bg_hex),
        "text": text,
        "muted": mix(text, bg_hex, 0.38),
        "caption": "#ffffff",
        "caption_outline": deeper[-1] if deeper else mix(bg_hex, "#000000", 0.35),
    }
    roles = {"bg": bg and bg["name"], "accent": accent and accent["name"]}
    if accent and out["accent"] != acc_hex:
        roles["accent"] += f" (site {acc_hex}, lightened to read on {bg_hex})"
    second = [c for c in accents if c is not accent and abs(_hue(c["hex"]) - _hue(acc_hex)) > 0.05]
    if second:
        out["accent_2"] = _readable(second[0]["hex"], bg_hex)
        roles["accent_2"] = second[0]["name"]
    return {"colors": out, "roles": roles}


def _hue(h):
    return colorsys.rgb_to_hsv(*_rgb(h))[0]


# ── fonts ────────────────────────────────────────────────────────────────────────────────────────────────────
def _google_files(family: str) -> list[dict]:
    slug = re.sub(r"[^a-z0-9]", "", family.lower())
    for lic in ("ofl", "apache", "ufl"):
        try:
            req = urllib.request.Request(f"https://api.github.com/repos/google/fonts/contents/{lic}/{slug}",
                                         headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                items = json.loads(r.read())
            return [i for i in items if i["name"].endswith(".ttf") and "italic" not in i["name"].lower()]
        except Exception:
            continue
    return []


def _download(url: str, out: Path) -> Path:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(out, "wb") as fh:
        shutil.copyfileobj(r, fh)
    return out


def _static(family: str, weight: int, folder: Path) -> Path | None:
    """One static .ttf of family at weight, named '<Family> <WeightName>' (a unique family name, so libass, ffmpeg,
    Pillow and Chromium all pick exactly this file)."""
    name = f"{family} {WEIGHTS[weight]}"
    out = folder / f"{re.sub(r'[^A-Za-z0-9]', '', family)}-{weight}.ttf"
    if out.exists():
        return out
    files = _google_files(family)
    if not files:
        return None
    from fontTools.ttLib import TTFont
    var = next((f for f in files if "[" in f["name"]), None)
    raw = folder / "src"
    raw.mkdir(parents=True, exist_ok=True)
    if var:
        src = raw / var["name"]
        if not src.exists():
            _download(var["download_url"], src)
        from fontTools.varLib import instancer
        font = TTFont(src)
        axes = {a.axisTag: a for a in font["fvar"].axes}
        loc = {t: a.defaultValue for t, a in axes.items()}
        if "wght" in axes:
            loc["wght"] = max(axes["wght"].minValue, min(axes["wght"].maxValue, weight))
        if "opsz" in axes:
            loc["opsz"] = axes["opsz"].maxValue        # big video text: the display optical size
        font = instancer.instantiateVariableFont(font, loc)
    else:
        want = WEIGHTS[weight].lower()
        pick = next((f for f in files if f["name"].lower().split("-")[-1].removesuffix(".ttf") == want), None) or \
            min(files, key=lambda f: abs(_weight_of(f["name"]) - weight))
        src = raw / pick["name"]
        if not src.exists():
            _download(pick["download_url"], src)
        font = TTFont(src)
    nt = font["name"]
    for rec in list(nt.names):
        if rec.nameID in (16, 17, 21, 22, 25):
            nt.removeNames(nameID=rec.nameID)
    ps = re.sub(r"[^A-Za-z0-9-]", "", f"{family.replace(' ', '')}-{WEIGHTS[weight]}")
    for nid, val in ((1, name), (2, "Regular"), (4, name), (6, ps), (3, f"viral-scout:{ps}")):
        nt.setName(val, nid, 3, 1, 0x409)
        nt.setName(val, nid, 1, 0, 0)
    font["OS/2"].usWeightClass = weight
    font.save(out)
    return out


def _weight_of(fname: str) -> int:
    n = fname.lower()
    for w, label in sorted(WEIGHTS.items(), key=lambda x: -len(x[1])):
        if label.lower() in n:
            return w
    return 400


def font_set(roles: dict, folder: Path) -> dict:
    """display 800 (headlines, captions), body 700 (labels) and body 400 (small text) as static files."""
    folder.mkdir(parents=True, exist_ok=True)
    display, body = roles.get("display"), roles.get("body") or roles.get("display")
    out, errors = {}, []
    for key, fam, wt in (("display", display, 800), ("body_bold", body, 700), ("body", body, 400)):
        if not fam:
            continue
        try:
            p = _static(fam, wt, folder)
            if p:
                out[key] = {"family": f"{fam} {WEIGHTS[wt]}", "base": fam, "weight": wt, "path": str(p)}
            else:
                errors.append(f"{fam}: not on Google Fonts")
        except Exception as e:  # noqa: BLE001 — a font that can't be fetched must not stop a video
            errors.append(f"{fam} {wt}: {e}")
    return {"files": out, "errors": errors}


# ── cache + layer ────────────────────────────────────────────────────────────────────────────────────────────
def folder(name: str) -> Path:
    return config.ROOT / "data" / "brand" / name


def source(cfg: dict) -> tuple[str, str] | None:
    st = cfg.get("studio") or {}
    v = cfg.get("video") or {}
    if str(v.get("brand", "")).lower() in ("off", "false", "no", "0") or os.environ.get("VIRAL_SCOUT_BRAND") == "off":
        return None
    repo = st.get("site_repo") or v.get("site_repo")
    if repo and "${" not in str(repo) and Path(str(repo)).is_dir():
        return "repo", str(Path(str(repo)))
    url = st.get("site_url") or (st.get("cta") or {}).get("link") or cfg.get("site")
    if url and str(url).startswith("http"):
        u = urllib.parse.urlparse(str(url))
        return "url", f"{u.scheme}://{u.netloc}/"
    return None


def _stale(data: dict, src) -> bool:
    if data.get("version") != VERSION or [data.get("kind"), data.get("source")] != list(src):
        return True
    if data.get("error"):
        return time.time() - data.get("at", 0) > RETRY_FAILED
    at = data.get("at", 0)
    for f in data.get("watch") or []:
        try:
            if Path(f).stat().st_mtime > at:
                return True
        except OSError:
            return True
    if src[0] == "url":
        return time.time() - at > 14 * 24 * 3600
    return any(not Path(f["path"]).exists() for f in (data.get("fonts") or {}).values())


def build(cfg: dict, refresh=False, quiet=True) -> dict | None:
    name = cfg.get("name") or Path(cfg.get("_path", "x")).stem
    src = source(cfg)
    if not src:
        return None
    d = folder(name)
    cache = d / "brand.json"
    data = {}
    if cache.exists():
        try:
            data = json.loads(cache.read_text(encoding="utf-8"))
        except ValueError:
            data = {}
    if data and not refresh and not _stale(data, src):
        return data
    kind, where = src
    try:
        found = read_repo(Path(where)) if kind == "repo" else read_url(where)
        pal = palette(found["colors"])
        fs = font_set(found["fonts"], d / "fonts")
        data = {"version": VERSION, "at": time.time(), "kind": kind, "source": where,
                "colors": pal.get("colors", {}), "roles": pal.get("roles", {}), "font_roles": found["fonts"],
                "fonts": fs["files"], "font_errors": fs["errors"], "watch": found["watch"],
                "site_colors": {c["name"]: c["hex"] for c in found["colors"][:24]}}
    except Exception as e:  # noqa: BLE001
        data = {"version": VERSION, "at": time.time(), "kind": kind, "source": where, "error": str(e)}
    d.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    _write_css(data, d / "brand.css")
    if not quiet or data.get("error") or data.get("font_errors"):
        msg = data.get("error") or "; ".join(data.get("font_errors") or [])
        if msg:
            print(f"brand ({name}): {msg}", file=sys.stderr)
    return data


def layer(cfg: dict) -> dict:
    """The part of video settings that comes from the site: {"colors": {...}, "fonts": {...}}; {} when unknown."""
    try:
        data = build(cfg)
    except Exception as e:  # noqa: BLE001 — never stop a video over the look
        print(f"brand: {e}", file=sys.stderr)
        return {}
    if not data or data.get("error"):
        return {}
    out = {"colors": dict(data.get("colors") or {})}
    fo = data.get("fonts") or {}
    fonts = {}
    if "display" in fo:
        fonts.update(display=fo["display"]["base"], caption=fo["display"]["family"], still_bold=fo["display"]["path"])
    if "body" in fo:
        fonts.update(body=fo["body"]["base"], still_regular=fo["body"]["path"])
    files = []
    for f in fo.values():          # by base family + weight (cards' CSS) and by unique name (captions)
        files += [{"family": f["base"], "weight": f["weight"], "path": f["path"]},
                  {"family": f["family"], "weight": f["weight"], "path": f["path"]}]
    if files:
        fonts["files"] = files
        fonts["dir"] = str(Path(next(iter(fo.values()))["path"]).parent)
    out["fonts"] = fonts
    return out


def _css_font(f: dict) -> str:
    return (f'@font-face {{ font-family: "{f["base"]}"; font-weight: {f["weight"]}; '
            f'src: url("{Path(f["path"]).resolve().as_uri()}"); }}')


def _write_css(data: dict, out: Path) -> None:
    """brand.css for hand-made HTML creatives (ads, stills): the site's fonts and the video roles as CSS variables."""
    if data.get("error"):
        return
    c = data.get("colors") or {}
    fo = data.get("fonts") or {}
    lines = [_css_font(f) for f in fo.values()]
    lines.append(":root {")
    lines += [f"  --brand-{k.replace('_', '-')}: {v};" for k, v in c.items()]
    lines += [f"  --site-{k}: {v};" for k, v in (data.get("site_colors") or {}).items()]
    if "display" in fo:
        lines.append(f'  --brand-font-display: "{fo["display"]["base"]}", system-ui, sans-serif;')
    if "body" in fo:
        lines.append(f'  --brand-font-body: "{fo["body"]["base"]}", system-ui, sans-serif;')
    lines.append("}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ── 3D films ─────────────────────────────────────────────────────────────────────────────────────────────────
def sync_film(v: dict, film: Path) -> list[str]:
    """work/brand.json (ffmpeg 0xRRGGBB colors that compose.py reads) and the brand fonts as work/fb.ttf (headlines)
    and work/fs.ttf (labels), so a film copied from another film or another business still comes out in this
    business's look."""
    work = film / "work"
    work.mkdir(parents=True, exist_ok=True)
    c = v.get("colors") or {}
    ff = lambda h: "0x" + str(h).lstrip("#").lower() if str(h).startswith("#") else str(h)
    data = {"accent": ff(c.get("accent", "#ffffff")), "text": ff(c.get("text", "#ffffff")),
            "muted": ff(c.get("muted", "#c8cee2")), "plate": ff(c.get("bg_deep", "#070b16")),
            "bg": ff(c.get("bg", "#0b1124")), "accent_2": ff(c.get("accent_2") or c.get("accent", "#ffffff")),
            "brand": v.get("brand", ""), "fonts": {}}
    done = []
    fo = v.get("fonts") or {}
    for dst, key in (("fb.ttf", "still_bold"), ("fs.ttf", "_body_bold")):
        p = fo.get(key) if key != "_body_bold" else next(
            (f["path"] for f in fo.get("files") or [] if int(f.get("weight", 0)) == 700 and " " in str(f.get("family"))), None)
        if p and Path(p).exists():
            shutil.copyfile(p, work / dst)
            data["fonts"][dst] = str(p)
            done.append(f"{dst} ← {Path(p).name}")
    (work / "brand.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return done


def report(cfg: dict, refresh=False) -> str:
    data = build(cfg, refresh=refresh, quiet=False)
    if not data:
        return "no brand source: set studio.site_repo (the site's code) or studio.site_url in the profile"
    if data.get("error"):
        return f"brand source {data['source']}: {data['error']}"
    lines = [f"source: {data['source']} ({data['kind']})", "colors (video roles):"]
    lines += [f"  {k:16} {v}" for k, v in data["colors"].items()]
    lines += [f"  picked: {json.dumps(data.get('roles'), ensure_ascii=False)}", "fonts:"]
    lines += [f"  {k:10} {f['family']:28} {f['path']}" for k, f in (data.get("fonts") or {}).items()]
    lines += [f"  ! {e}" for e in data.get("font_errors") or []]
    lines.append(f"css for HTML creatives: {folder(cfg.get('name', '')) / 'brand.css'}")
    lines.append("the profile's own video.colors / video.fonts override any of these")
    return "\n".join(lines)


def as_json(cfg: dict, v: dict, refresh=False) -> dict:
    """What the dashboard's Brand look section shows: the source, the site's colors, the profile's overrides, the
    colors videos really use, and the font files."""
    src = source(cfg)
    data = build(cfg, refresh=refresh) if src else None
    own = {k: c for k, c in ((cfg.get("video") or {}).get("colors") or {}).items() if c}
    fonts = []
    for role, f in ((data or {}).get("fonts") or {}).items():
        fonts.append({"role": role, "family": f["family"], "base": f["base"], "weight": f["weight"],
                      "file": Path(f["path"]).name})
    return {
        "source": src and {"kind": src[0], "where": src[1]},
        "error": (data or {}).get("error"),
        "at": (data or {}).get("at"),
        "site": (data or {}).get("colors") or {},
        "roles": (data or {}).get("roles") or {},
        "site_colors": (data or {}).get("site_colors") or {},
        "overrides": own,
        "colors": {k: c for k, c in (v.get("colors") or {}).items() if c},
        "fonts": fonts,
        "font_errors": (data or {}).get("font_errors") or [],
        "fonts_in_use": {k: (v.get("fonts") or {}).get(k) for k in ("display", "body", "caption")},
    }
