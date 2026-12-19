import os

# Tests never read a business's website for its colors and fonts (video/brand.py): no network, no data/brand/ cache.
os.environ.setdefault("VIRAL_SCOUT_BRAND", "off")
