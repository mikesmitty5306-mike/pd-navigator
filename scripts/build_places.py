"""Build the offline city index from the GeoNames cities1000 and countryInfo dumps."""

import gzip
import io
import sys
import zipfile
from pathlib import Path

with zipfile.ZipFile(sys.argv[1]) as z:
    rows = [
        line.rstrip().split("\t") for line in io.TextIOWrapper(z.open("cities1000.txt"), encoding="utf-8")
    ]
rows.sort(key=lambda r: int(r[14] or 0), reverse=True)
with gzip.open(Path("pdnav/assets/places.tsv.gz"), "wt", encoding="utf-8", compresslevel=9) as f:
    for r in rows[:70000]:
        print(r[1], r[8], r[10], round(float(r[4]), 3), round(float(r[5]), 3), sep="\t", file=f)
