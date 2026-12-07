"""Prepare the Pages artifact and the version-controlled public counts."""

import argparse
import base64
import gzip
import json
import re
import shutil
import sqlite3
from pathlib import Path

from . import config


def check_database(path):
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {"articles", "trials", "tags", "ingest_state", "source_trials", "ingest_runs", "settings"}
        if required - tables or tables - required - {"sqlite_sequence", "registry_before"}:
            raise ValueError("Expected a stripped release database.")
        if "fit" in {r[1] for r in conn.execute("PRAGMA table_info(trials)")}:
            raise ValueError("Release database contains a personal fit column.")
        for name in {"trials", "registry_before"} & tables:
            if conn.execute(f"""SELECT 1 FROM {name} WHERE json_type(data,'$.fit') IS NOT NULL
                OR json_type(data,'$.fit_reasons') IS NOT NULL LIMIT 1""").fetchone():
                raise ValueError("Release database contains personal fit fields.")
        if conn.execute("""SELECT 1 FROM settings WHERE key NOT IN
            ('coverage:pubmed:None:None','coverage:europepmc:None:None','taxonomy_signature') LIMIT 1""").fetchone():
            raise ValueError("Release database contains private settings.")
    finally:
        conn.close()


def public_files(html):
    snapshot = json.loads(
        re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S)[1]
    )
    if snapshot["private"] or "defaults" in snapshot:
        raise ValueError("Expected a public export.")
    records = json.loads(gzip.decompress(base64.b64decode(snapshot["records"])))
    research = {key: snapshot[key] for key in ("research", "top", "years", "evidence", "funnel")}
    research["trials"] = sorted(records, key=lambda r: r["id"])
    files = {"counts.json": snapshot["stats"], "snapshot.json": research}
    return {
        name: json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        for name, value in files.items()
    }


def assemble(export_path, root):
    site = root / "_site"
    public = root / "public-data"
    site.mkdir(exist_ok=True)
    public.mkdir(exist_ok=True)
    shutil.copyfile(export_path, site / "index.html")
    files = public_files(export_path.read_text())
    for name, contents in files.items():
        (public / name).write_text(contents)
    if {p.name for p in site.iterdir()} != {"index.html"} or {
        p.name for p in public.iterdir()
    } != files.keys():
        raise ValueError("Unexpected files in publication directories.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["assemble", "check", "checkpoint"])
    action = parser.parse_args().action
    if action == "check":
        check_database(config.DB_PATH)
    elif action == "checkpoint":
        conn = sqlite3.connect(config.DB_PATH.resolve().as_uri() + "?mode=rw", uri=True)
        try:
            if conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
                raise SystemExit("Database busy during checkpoint.")
        finally:
            conn.close()
    else:
        assemble(config.EXPORT_PATH, Path.cwd())
