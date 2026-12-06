import json
import re

from test_sources import study

from pdnav import config, pipeline
from pdnav.export import export, snapshot
from pdnav.places import locate
from pdnav.storage import Store
from pdnav.web.app import create_app


def test_portable_private_split(tmp_path, monkeypatch):
    db = tmp_path / "db"
    s = Store(db)
    pipeline.save_trial(s, study())
    s.commit()
    monkeypatch.setattr(
        config, "profile", lambda: dict(age=62, home_city="PRIVATE-CITY", treating_neurologist="SECRET")
    )
    html = export(s, tmp_path / "page.html").read_text()
    assert len(html.encode()) <= 3_000_000 and "PRIVATE-CITY" not in html and "SECRET" not in html
    data = json.loads(re.search(r'id="data">(.*?)</script>', html, re.S)[1])
    assert not data["private"] and data["stats"]["trials"] == 1 and data["places"]
    local = create_app(db).test_client().get("/")
    assert local.status_code == 200 and b"PRIVATE-CITY" in local.data
    assert locate("Paris, France") == locate("Paris, FR")


def test_refresh_completion_preserves_snapshot_source_time(tmp_path):
    db = tmp_path / "db"
    store = Store(db)
    job = store.start_run("refresh")
    store.finish_run(store.start_run("pubmed"), 1, "ok")
    source_time = "2025-01-02T03:00:00+00:00"
    store.conn.execute("UPDATE ingest_runs SET finished_at=? WHERE source='pubmed'", (source_time,))
    store.finish_run(store.start_run("europepmc"), 0, "error")
    during = snapshot(store)
    store.finish_run(job, 1, "ok")
    after = snapshot(store)
    assert during["updated"] == after["updated"] == source_time
    assert during["history"] == after["history"]
    assert [row["source"] for row in after["history"]] == ["europepmc", "pubmed"]
    assert b"Data updated " + source_time.encode() in create_app(db).test_client().get("/articles").data
    store.close()
