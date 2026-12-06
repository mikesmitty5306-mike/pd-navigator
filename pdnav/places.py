"""Offline GeoNames places, in population order. Country names and codes both work."""

import gzip
import json
import unicodedata
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).parent / "assets"


def normalize(s):
    return "".join(
        c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c)
    ).strip()


@lru_cache(maxsize=1)
def places():
    countries = json.loads((ASSETS / "countries.json").read_text())
    index = {}
    with gzip.open(ASSETS / "places.tsv.gz", "rt", encoding="utf8") as f:
        for line in f:
            city, cc, region, lat, lon = line.rstrip().split("\t")
            for label in (
                city,
                f"{city}, {cc}",
                f"{city}, {countries.get(cc, cc)}",
                f"{city}, {region}, {cc}",
            ):
                index.setdefault(normalize(label), (float(lat), float(lon)))
    return index


def locate(city):
    if not city:
        return None
    parts = city.split(",")
    if len(parts) == 2:
        try:
            lat, lon = map(float, parts)
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return lat, lon
        except ValueError:
            pass
    return places().get(normalize(city))
