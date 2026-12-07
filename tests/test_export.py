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
    assert local.status_code == 200 and b"PRIVATE-CITY" not in local.data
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


def test_explained_grades_in_both_editions(tmp_path):
    from pdnav.models import Article

    path = tmp_path / "test.db"
    store = Store(path)
    pipeline.save_article(
        store,
        Article(
            "one",
            title="Ambroxol in LRRK2 carriers",
            pub_types=["Clinical Trial"],
            abstract="Ambroxol significantly improved motor scores.",
            sources=["pubmed", "europepmc"],
        ),
    )
    store.commit()
    client = create_app(path).test_client()
    for html in (client.get("/").get_data(as_text=True), export(store, tmp_path / "out.html").read_text()):
        assert 'href="#grades">Grades</a>' in html
        assert 'href="#top">Trials for me</a>' in html
        assert html.index('<section id="top"') < html.index('<section id="home"')
        assert (
            "No treatment has yet been proven to slow Parkinson's. That's true of every approach below, and it's why so many trials are running. These stages show how far each idea has got."
            in html
        )
        established = '<strong class="grade-badge">A</strong> · <strong>Proven for symptoms</strong>'
        assert html.index('<section id="grades"><h2>Grades</h2>') < html.index(established)
        assert html.index(established) < html.index('id="symptom-research"') < html.index('id="mechanism-list"')
        assert "How this is measured" in html
        assert "PubMed + Europe PMC − papers in both = total papers" in html
        assert "Each paper is counted once." in html
        data = json.loads(re.search(r'id="data">(.*?)</script>', html, re.S)[1])
        assert data["funnel"] == {
            "PubMed": 1,
            "Europe PMC": 1,
            "In both (counted once)": 1,
            "Studies found": 0,
            "Parkinson's studies kept (after filtering)": 0,
        }
        for grade in data["research"]:
            assert bool(grade["stageReason"]) == bool(grade["stage"])
            assert f"→ {grade['clinSupport']:g} " in grade["clinicalExplanation"]
            assert f"→ {grade['preSupport']:g} " in grade["labExplanation"]
            assert f"→ {grade['trialRecord']['score']:g} " in grade["trialExplanation"]
    detail = client.get("/mechanisms/lysosome").get_data(as_text=True)
    assert '<strong class="grade-badge">D</strong> · <strong>Early research</strong>: the evidence score is below 45.' in detail
    assert "1 positive, 0 negative, 0 mixed human result → 42.67" in detail
    assert "0 positive, 0 negative, 0 mixed lab results → 40" in detail
    assert "0 matching interventional trials" in detail
    assert "Reading only" in client.get("/articles?mechanism=lrrk2").get_data(as_text=True)
    assert "Counted as positive" in client.get("/articles?mechanism=lysosome").get_data(as_text=True)
