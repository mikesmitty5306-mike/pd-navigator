"""Create a release asset by copying public columns into a fresh SQLite file."""

import gzip
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

from . import config
from .storage import SCHEMA


def build(source, output):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        db = Path(tmp) / "public.sqlite3"
        conn = sqlite3.connect(db, uri=True)
        try:
            conn.executescript(SCHEMA)
            conn.execute("ATTACH DATABASE ? AS src", (Path(source).resolve().as_uri() + "?mode=ro",))
            # Generated columns and indexes are rebuilt from public source records.
            for table in ("articles", "tags", "ingest_state", "source_trials"):
                cols = ",".join(r[1] for r in conn.execute(f"PRAGMA main.table_info({table})"))
                conn.execute(f"INSERT INTO main.{table} ({cols}) SELECT {cols} FROM src.{table}")
            conn.execute("""INSERT INTO main.trials(nct_id,status,data,updated_at)
                SELECT nct_id,status,json_remove(data,'$.fit','$.fit_reasons'),updated_at FROM src.trials""")
            conn.execute("""INSERT INTO main.ingest_runs(source,started_at,finished_at,n_items,status)
                SELECT source,started_at,finished_at,n_items,status FROM src.ingest_runs
                WHERE source IN ('pubmed','europepmc','clinicaltrials') ORDER BY id""")
            conn.execute("""INSERT INTO main.settings SELECT key,value FROM src.settings
                WHERE key IN ('coverage:pubmed:None:None','coverage:europepmc:None:None','taxonomy_signature')""")
            conn.commit()
            if conn.execute("PRAGMA main.integrity_check").fetchone()[0] != "ok":
                raise ValueError("Seed integrity check failed")
        finally:
            conn.close()
        archive = Path(tmp) / "pdnav.sqlite3.gz"
        with db.open("rb") as src, gzip.GzipFile(archive, "wb", compresslevel=6, mtime=0) as out:
            shutil.copyfileobj(src, out)
        os.replace(archive, output)


if __name__ == "__main__":
    build(config.DB_PATH, Path("seed/pdnav.sqlite3.gz"))
