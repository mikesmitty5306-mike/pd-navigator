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
    stages = [g.summary() for g in analysis.rank_mechanisms(store)]
    assert next(g for g in stages if g["id"] == "lysosome")["trialRecord"]["phase"] == 2
    biomarkers = next(g for g in stages if g["id"] == "biomarkers")
    assert biomarkers["grade"] is biomarkers["stage"] is biomarkers["stageReason"] is None
    items, total = store.search_articles(q="LRRK2", mechanism="lrrk2")
    assert total == 1 and items[0].category == "genetic_pd"
    (r,) = analysis.rank_trials([t], store.all_tags("trial"), stages)
    assert r["score"] == round(sum(r["parts"].values()), 2)
    t.status = "TERMINATED"
    t.why_stopped = "Futility at interim analysis"
    pipeline.save_trial(store, t)
    assert next(g.summary() for g in analysis.rank_mechanisms(store) if g.mechanism.id == "lysosome")[
        "trialRecord"
    ]["stopped"]


def test_results_drive_stages():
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


def test_stage_boundaries_from_evidence_and_phase():
    from collections import Counter

    from pdnav.mechanisms import BY_ID

    g = analysis.MechanismScore(BY_ID["lrrk2"], clinical=Counter(positive=8, negative=5))
    for phase, boundary, at, below in (
        (4, 65, ("A", "Encouraging human results"), ("B", "Being tested in people")),
        (2, 55, ("B", "Being tested in people"), ("C", "Early human testing")),
        (0, 45, ("C", "Early human testing"), ("D", "Early research")),
    ):
        g.phase = phase
        g.lab = Counter(positive=8, negative=5)
        row = g.summary()
        assert row["success"] == boundary and (row["grade"], row["stage"]) == at
        g.lab = Counter(positive=5, negative=5)
        row = g.summary()
        assert row["success"] == boundary - 2.5 and (row["grade"], row["stage"]) == below

    g.active_phase1 = 2
    assert g.research_stage(55)[0] == "Being tested in people"
    g.active_phase2_3 = 1
    assert g.research_stage(55) == ("Being tested in people", "1 active phase 2–3 trial.")
    assert g.research_stage(65)[0] == "Encouraging human results"
