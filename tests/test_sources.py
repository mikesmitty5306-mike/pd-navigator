import json
from datetime import date
from pathlib import Path

from pdnav.models import Trial
from pdnav.screen import relevant
from pdnav.sources import clinicaltrials, europepmc, pubmed

FIX = Path(__file__).parent / "fixtures"


def study():
    return clinicaltrials.parse_study(json.loads((FIX / "registry.json").read_text()))


def test_pubmed_parse():
    (a,) = pubmed.parse_efetch((FIX / "pubmed.xml").read_bytes())
    assert (a.uid, a.year, a.doi) == ("pmid:111", 2024, "10.1/ABC")
    assert "genetic PD" in a.title and a.abstract.startswith("BACKGROUND:") and a.authors == ["Doe J"]


def test_europepmc_preprint_parse(monkeypatch):
    monkeypatch.setattr(europepmc, "get_json", lambda *args: json.loads((FIX / "epmc.json").read_text()))
    (a,) = europepmc.search()
    assert a.is_preprint and a.uid == "doi:10.2/x" and a.title == "x PD" and a.authors == ["A B", "C D"]


def test_unrelated_trials_dropped():
    assert relevant(study())
    assert not relevant(
        Trial(
            "NCT1",
            title="PD research",
            conditions=["Parkinson Disease"],
            eligibility="Inclusion Criteria: PSP\nExclusion Criteria: Parkinson Disease",
        )
    )


def test_windows(monkeypatch):
    monkeypatch.setattr(pubmed, "_esearch", lambda q, a, b: {"count": 9001 if a != b else 1, "day": a})
    assert len(list(pubmed._windows("pd", date(2020, 1, 1), date(2020, 1, 2)))) == 2


def test_registry_update_query(monkeypatch):
    calls = []
    monkeypatch.setattr(clinicaltrials, "get_json", lambda u, p: calls.append(p) or {"studies": []})
    list(clinicaltrials.search(since=date(2025, 1, 2)))
    assert calls[0]["filter.advanced"] == "AREA[LastUpdatePostDate]RANGE[2025-01-02,MAX]"


def test_exclusion_without_colon():
    assert not relevant(
        Trial(
            "NCT1", eligibility="Inclusion criteria\nEssential tremor\nExclusion criteria\nParkinson disease"
        )
    )


def test_full_run_backfills_completed_recent_window(monkeypatch):
    from pdnav import pipeline
    from pdnav.storage import Store

    calls = []

    def search(**params):
        calls.append(params)
        return iter(())

    store = Store(":memory:")
    monkeypatch.setattr(pubmed, "search", search)
    pipeline.ingest(store, ["pubmed"], since=date(2015, 1, 1))
    pipeline.ingest(store, ["pubmed"])
    assert any(p.get("until") == date(2014, 12, 31) for p in calls)
    assert store.conn.execute("SELECT full_date FROM ingest_state").fetchone()[0]


def test_incomplete_pubmed_history_recovers_by_explicit_id(monkeypatch):
    monkeypatch.setattr(
        pubmed, "_windows", lambda *a: [{"idlist": ["111"], "count": "1", "webenv": "fixture", "querykey": 1}]
    )
    calls = []

    def get(url, p):
        calls.append(p)
        return (FIX / "pubmed.xml").read_bytes() if "id" in p else b"<PubmedArticleSet/>"

    monkeypatch.setattr(pubmed, "get", get)
    (a,) = pubmed.search()
    assert a.pmid == "111" and calls[1]["id"] == "111"


def test_malformed_full_registry_preserves_previous_records(monkeypatch):
    from pdnav import pipeline
    from pdnav.storage import Store

    store = Store(":memory:")
    pipeline.save_trial(store, study())
    store.commit()
    monkeypatch.setattr(clinicaltrials, "get_json", lambda *args: {"error": "down"})
    pipeline.ingest(store, ["clinicaltrials"])
    assert store.get_trial(study().nct_id) and store.recent_runs(1)[0]["status"] == "error"
    assert not store.conn.execute("SELECT 1 FROM ingest_state").fetchone()


def test_short_europepmc_cursor_keeps_watermark(monkeypatch):
    from pdnav import pipeline
    from pdnav.storage import Store

    data = json.loads((FIX / "epmc.json").read_text())
    data.update(hitCount=2, nextCursorMark="*")
    monkeypatch.setattr(europepmc, "get_json", lambda *args: data)
    store = Store(":memory:")
    pipeline.ingest(store, ["europepmc"])
    assert store.recent_runs(1)[0]["status"] == "error"
    assert not store.conn.execute("SELECT 1 FROM ingest_state").fetchone()


def test_short_registry_cursor_keeps_full_directory(monkeypatch):
    from pdnav import pipeline
    from pdnav.storage import Store

    store = Store(":memory:")
    pipeline.save_trial(store, study())
    store.commit()
    monkeypatch.setattr(clinicaltrials, "get_json", lambda *args: {"totalCount": 1, "studies": []})
    pipeline.ingest(store, ["clinicaltrials"])
    assert store.get_trial(study().nct_id)
    assert "0 of 1" in store.recent_runs(1)[0]["message"]


def test_europepmc_recovers_large_gateway_response(monkeypatch):
    from pdnav.http import FetchError

    pages = []

    def get(url, params):
        pages.append((params["cursorMark"], params["pageSize"]))
        if len(pages) == 1:
            raise FetchError("HTTP 503 from www.ebi.ac.uk")
        return json.loads((FIX / "epmc.json").read_text())

    monkeypatch.setattr(europepmc, "get_json", get)
    assert len(list(europepmc.search())) == 1
    assert pages == [("*", 1000), ("*", 500)]


def test_europepmc_counts_distinct_ids_and_keeps_publications(monkeypatch):
    article = json.loads((FIX / "epmc.json").read_text())["resultList"]["result"][0]
    data = {
        "hitCount": 4,
        "resultList": {"result": [
            article, article, dict(article, source="PAT"), dict(article, source="ETH"),
            dict(article, source="CBA"),
        ]},
    }
    monkeypatch.setattr(europepmc, "get_json", lambda *args: data)
    rows = list(europepmc.search())
    assert len(rows) == 2 and sum(row.is_preprint for row in rows) == 1


def test_retag_cleans_historical_patent_and_tags():
    from pdnav import pipeline
    from pdnav.models import Article
    from pdnav.storage import Store

    store = Store(":memory:")
    a = Article("epmc:PAT:sample", sources=["europepmc"], alt_url="https://europepmc.org/article/PAT/sample")
    store.put_article(a, {"lrrk2": ["LRRK2"]})
    pipeline.retag(store)
    assert store.get_article(a.uid) is None and not store.tags_for("article", a.uid)
