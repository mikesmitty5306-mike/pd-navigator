"""Offline GeoNames places, in population order. Country names and codes both work."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import unicodedata

ASSETS=Path(__file__).parent/"assets"


def normalize(s):
    return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c)).strip()


@lru_cache(maxsize=1)
def places():
    countries=json.loads((ASSETS/"countries.json").read_text())
    index={}
    with gzip.open(ASSETS/"places.tsv.gz","rt",encoding="utf8") as f:
        for line in f:
            city,cc,region,lat,lon=line.rstrip().split("\t")
            for label in (city,f"{city}, {cc}",f"{city}, {countries.get(cc,cc)}",f"{city}, {region}, {cc}"):
                index.setdefault(normalize(label),(float(lat),float(lon)))
    return index


def locate(city):
    return places().get(normalize(city)) if city else None
