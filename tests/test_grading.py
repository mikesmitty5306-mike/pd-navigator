from collections import Counter

import pytest

from pdnav import analysis, grading, pipeline
from pdnav.export import snapshot
from pdnav.mechanisms import BY_ID, tag_text
from pdnav.models import Article, Trial
from pdnav.storage import Store


def add_paper(store, uid, title, abstract, pub_type="Clinical Trial"):
    pipeline.save_article(store, Article(uid, title=title, abstract=abstract, pub_types=[pub_type]))


def test_paper_must_test_the_intervention_and_retains_background_tags():
    s = Store(":memory:")
    add_paper(
        s,
        "one",
        "Ambroxol in Parkinson disease",
        "BACKGROUND: LRRK2 inhibition is under study. We tested ambroxol. "
        "Ambroxol significantly improved motor scores.",
    )
    add_paper(
        s,
        "two",
        "LRRK2 variants in mice",
        "We tested an LRRK2 kinase inhibitor. The treatment reduced neuronal loss.",
        "Animal Model",
    )
    add_paper(
        s,
        "three",
        "Levodopa in LRRK2 carriers",
        "Ambroxol has been studied in PD. Levodopa significantly improved motor function.",
    )
    grades = {g["id"]: g for g in snapshot(s)["grades"]}
    assert grades["lysosome"]["clinical"] == {"positive": 1, "reading only": 1}
    assert grades["lrrk2"]["clinical"] == {"reading only": 2}
    assert grades["lrrk2"]["lab"] == {"positive": 1}
    assert {p["title"] for p in grades["lrrk2"]["papers"] if not p["gradedOutcome"]} == {
        "Ambroxol in Parkinson disease",
        "Levodopa in LRRK2 carriers",
    }
    assert grades["lrrk2"]["articles"] == s.search_articles(mechanism="lrrk2")[1] == 3


@pytest.mark.parametrize("joiner", [", whereas ", " and "])
def test_outcomes_are_assigned_to_the_tested_arm(joiner):
    text = "Ambroxol significantly improved motor scores" + joiner + "exenatide did not improve gait."
    assert grading.paper_results("", text, "mixed", ["lysosome", "glp1"]) == {
        "lysosome": "positive",
        "glp1": "negative",
    }


@pytest.mark.parametrize(
    "title, abstract, disposition",
    [
        ("Ambroxol in PD", "Ambroxol was well tolerated.", "safety"),
        ("Ambroxol in PD", "There was no significant difference in adverse events.", "safety"),
        ("Safety study of ambroxol", "The study met its primary endpoint.", "safety"),
        (
            "Ambroxol in healthy volunteers",
            "Ambroxol significantly improved motor function.",
            "healthy volunteers",
        ),
        ("Ambroxol", "We enrolled healthy adults. The study met its primary endpoint.", "healthy volunteers"),
        (
            "Ambroxol in PD",
            "Ambroxol was well tolerated. Ambroxol significantly improved motor scores.",
            "positive",
        ),
    ],
)
def test_neutral_reports_are_listed(title, abstract, disposition):
    s = Store(":memory:")
    add_paper(s, "a", title, abstract)
    g = next(g for g in snapshot(s)["grades"] if g["id"] == "lysosome")
    assert g["clinical"] == {disposition: 1}
    (paper,) = g["papers"]
    assert paper["title"] == title and g["articles"] == 1
    if disposition in grading.DIRECTIONS:
        assert paper["gradedOutcome"] == "positive" and g["clinSupport"] > 40
    else:
        assert paper["gradedOutcome"] is None and g["clinSupport"] == 40


@pytest.mark.parametrize(
    "counts,expected",
    [
        ({}, 40),
        ({"positive": 3}, 52),
        ({"negative": 3}, 34),
        ({"mixed": 10}, 50),
        ({"negative": 2, "positive": 6, "mixed": 2}, 100 * 8 / 12),
        ({"positive": 20}, 100 * 21 / 22),
    ],
)
def test_support_prior_and_confidence(counts, expected):
    assert analysis.Grade.support(Counter(counts)) == pytest.approx(expected)


@pytest.mark.parametrize("human,limited,letter", [(0, True, "C"), (2, True, "C"), (3, False, "A")])
def test_limited_evidence_caps_high_grades(human, limited, letter):
    g = analysis.Grade(
        BY_ID["lrrk2"],
        phase=4,
        active=4,
        lab=Counter(positive=100),
        clinical=Counter(positive=human, safety=20),
    )
    assert (g.summary()["limited"], g.summary()["grade"]) == (limited, letter)


def test_only_targeted_interventional_studies_drive_trial_record():
    s = Store(":memory:")

    def trial(nct, study_type, phase, arms, **kwargs):
        t = Trial(
            nct,
            title="Study of LRRK2 and alpha-synuclein aggregation",
            interventions=arms,
            study_type=study_type,
            phases=[phase],
            **kwargs,
        )
        s.put_trial(t, pipeline.annotate_trial(t, {}))

    trial(
        "matching",
        "INTERVENTIONAL",
        "PHASE2",
        [{"name": "Study drug", "aliases": ["DNL151"]}],
        status="RECRUITING",
    )
    trial(
        "matching-stop",
        "INTERVENTIONAL",
        "PHASE1",
        [{"name": "XYZ", "description": "XYZ is a selective LRRK2 inhibitor."}],
        status="TERMINATED",
        why_stopped="Futility",
    )
    trial("observation", "OBSERVATIONAL", "PHASE4", [{"name": "DNL151"}], status="RECRUITING")
    trial(
        "mention",
        "INTERVENTIONAL",
        "PHASE4",
        [{"name": "Unrelated", "description": "The study measures LRRK2 levels."}],
        status="TERMINATED",
        why_stopped="Futility",
    )
    trial(
        "symptomatic",
        "INTERVENTIONAL",
        "PHASE4",
        [{"name": "Levodopa", "description": "Levodopa targets LRRK2."}],
        status="RECRUITING",
    )
    grades = {g.mechanism.id: g for g in analysis.rank_mechanisms(s)}
    lrrk2 = grades["lrrk2"]
    assert set(lrrk2.trial_ids) == {"matching", "matching-stop"}
    assert lrrk2.summary()["trialRecord"] == dict(
        phase=2, active=1, score=33, stopped=[dict(id="matching-stop", reason="Futility")]
    )
    assert "2 matching interventional trials" in lrrk2.summary()["trialExplanation"]
    assert "→ 33" in lrrk2.summary()["trialExplanation"]
    assert grades["symptomatic"].phase == 4 and grades["asyn_aggregation"].phase == 0


def test_study_population_and_safety_only_registry_trials():
    for title in ("Ambroxol in healthy volunteers", "Safety and tolerability of ambroxol"):
        trial = Trial("NCT1", title=title, study_type="INTERVENTIONAL", interventions=[{"name": "ambroxol"}])
        assert not grading.trial_mechanisms(trial, tag_text(trial.text))


@pytest.mark.parametrize(
    "method",
    [
        "We tested compound X, a selective LRRK2 inhibitor.",
        "We administered X targeting LRRK2.",
        "Participants received XYZ, which inhibits LRRK2.",
    ],
)
def test_explicit_target_of_unlisted_intervention(method):
    text = method + " The treatment significantly improved motor scores."
    assert grading.paper_results("", text, "positive", ["lrrk2"]) == {"lrrk2": "positive"}


def test_earlier_study_does_not_supply_the_current_intervention():
    text = (
        "BACKGROUND: Several interventions have been proposed. Ambroxol significantly improved gait. "
        "METHODS: We tested levodopa. RESULTS: The treatment did not improve gait."
    )
    assert grading.paper_results("", text, "mixed", ["symptomatic", "lysosome"]) == {
        "symptomatic": "negative",
        "lysosome": "reading only",
    }


def test_safety_objective_and_generic_success_do_not_count_as_efficacy():
    text = "We tested ambroxol for safety and tolerability. The study met its primary endpoint."
    assert grading.paper_results("Ambroxol in Parkinson disease", text, "positive", ["lysosome"]) == {
        "lysosome": "safety"
    }


def test_separate_arms_reporting_safety_and_efficacy():
    text = "Ambroxol was well tolerated and levodopa significantly improved gait."
    results = grading.paper_results("", text, "positive", ["lysosome", "symptomatic"])
    assert results["lysosome"] not in grading.DIRECTIONS and results["symptomatic"] == "positive"
