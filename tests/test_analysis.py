from urllib.parse import unquote

from test_sources import FIX, study

from pdnav import analysis, pipeline
from pdnav.models import Article
from pdnav.sources.pubmed import parse_efetch
from pdnav.storage import Store


def test_trial_parse_and_enrollment():
    t = study()
    pipeline.annotate_trial(t, {"age": 60})
    assert t.is_open and t.max_phase == 2 and t.fit == "likely_eligible"
    info = analysis.enrollment_info(t, 40.71, -74.01, {"age": 60})
    assert info["sites"][0]["facility"] == "Near Clinic"
    assert info["mailto"].startswith("mailto:study@example.org?subject=")
    assert "- Age: 60" in unquote(info["mailto"])
    assert info["inclusion"] == ["Diagnosis of Parkinson disease", "Age 30-80"] and info["exclusion"] == [
        "Dementia"
    ]
    assert (
        analysis.filter_trials([t], age=25) == []
        and len(analysis.filter_trials([t], country="Japan", age=60)) == 1
    )


def test_ranking():
    store = Store(":memory:")
    pipeline.save_article(store, next(parse_efetch((FIX / "pubmed.xml").read_bytes())))
    t = study()
    t.design = {"primaryPurpose": "TREATMENT", "allocation": "RANDOMIZED"}
    pipeline.save_trial(store, t)
    grades = [g.summary() for g in analysis.rank_mechanisms(store)]
    assert next(g for g in grades if g["id"] == "lysosome")["trialRecord"]["phase"] == 2
    assert next(g for g in grades if g["id"] == "biomarkers")["grade"] == "n/a"
    items, total = store.search_articles(q="LRRK2", mechanism="lrrk2")
    assert total == 1 and items[0].category == "genetic_pd"
    (r,) = analysis.rank_trials([t], store.all_tags("trial"), grades)
    assert r["score"] == round(sum(r["parts"].values()), 2)
    t.status = "TERMINATED"
    t.why_stopped = "Futility at interim analysis"
    pipeline.save_trial(store, t)
    assert next(g.summary() for g in analysis.rank_mechanisms(store) if g.mechanism.id == "lysosome")[
        "trialRecord"
    ]["stopped"]


def test_results_drive_grades():
    store = Store(":memory:")
    for i in range(6):
        pipeline.save_article(
            store,
            Article(
                str(i),
                title="Ambroxol",
                abstract="Significantly improved motor scores.",
                pub_types=["Clinical Trial"],
            ),
        )
    g = next(g.summary() for g in analysis.rank_mechanisms(store) if g.mechanism.id == "lysosome")
    assert g["clinSupport"] == 68.5 and not g["limited"]


def test_report_uses_recruiting_site_distance():
    t = study()
    t.locations[1]["status"] = "COMPLETED"
    assert not analysis.filter_trials([t], status="recruiting", lat=42.36, lon=-71.06, max_km=100)


def test_safety_negation_in_stop_reason():
    assert analysis.adverse_stop("Business reasons; not due to safety or efficacy concerns.") is None
    assert analysis.adverse_stop("No safety issues were observed.") is None
    assert analysis.adverse_stop("Safety visits were carried out.") is None
    assert analysis.adverse_stop("Insufficient efficacy. Not due to safety.") == "futility"
    assert analysis.adverse_stop("New safety information") == "safety"


def test_grade_boundaries_from_evidence_and_phase():
    from collections import Counter

    from pdnav.mechanisms import BY_ID

    g = analysis.Grade(BY_ID["lrrk2"], clinical=Counter(positive=8, negative=5))
    for phase, boundary, grade_at, grade_below in ((4, 65, "A", "B"), (2, 55, "B", "C"), (0, 45, "C", "D")):
        g.phase = phase
        g.lab = Counter(positive=8, negative=5)
        row = g.summary()
        assert (row["success"], row["grade"]) == (boundary, grade_at)
        g.lab = Counter(positive=5, negative=5)
        row = g.summary()
        assert (row["success"], row["grade"]) == (boundary - 2.5, grade_below)
