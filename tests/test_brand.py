from viral_scout.video import brand

CSS = """
@theme { --font-display: var(--font-manrope), system-ui; --font-sans: var(--font-inter), system-ui; }
:root { --paper: #F6F6F4; --ink: #15181C; --navy: #1C2B3A; --navy-2: #26394D; --rust: #C2410C; --amber: #F5A524;
        --success: #15803D; }
.btn { background: var(--rust); } .hero { background: var(--navy); color: var(--paper); } .x { color: var(--rust); }
"""
CODE = """
import { Inter, Manrope } from "next/font/google";
const manrope = Manrope({ subsets: ["latin"], variable: "--font-manrope", weight: ["600", "800"] });
const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
"""


def test_site_tokens_become_video_roles():
    found = brand._from_texts(CSS, CODE, CSS + CODE + " rust rust navy")
    assert found["fonts"] == {"display": "Manrope", "body": "Inter"}
    pal = brand.palette(found["colors"])
    c = pal["colors"]
    assert c["bg"] == "#1c2b3a"                       # the saturated dark brand color, not the near-black ink
    assert c["bg_light"] == "#26394d"                 # its own lighter step
    assert c["text"] == "#f6f6f4"
    assert pal["roles"]["accent"].startswith("rust")  # the most-used brand color, not the status green
    assert brand.contrast(c["accent"], c["bg"]) >= 3.0
    assert c["accent_2"] == "#f5a524"


def test_source(monkeypatch):
    monkeypatch.setenv("VIRAL_SCOUT_BRAND", "on")
    assert brand.source({"studio": {}}) is None
    assert brand.source({"studio": {"cta": {"link": "https://example.com/x"}}}) == ("url", "https://example.com/")
    assert brand.source({"studio": {"cta": {"link": "https://example.com/x"}}, "video": {"brand": "off"}}) is None
    monkeypatch.setenv("VIRAL_SCOUT_BRAND", "off")
    assert brand.source({"studio": {"cta": {"link": "https://example.com/x"}}}) is None
