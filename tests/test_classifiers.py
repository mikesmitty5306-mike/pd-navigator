import pytest
from pdnav import mechanisms as m
from pdnav.models import Article, Trial


def test_tagging_and_classifiers():
    assert {"asyn_aggregation","neuroinflammation"} <= m.tag_text("Anle138b reduced alpha-synuclein aggregation and microglial activation").keys()
    assert m.article_category("LRRK2")=="genetic_pd"
    assert m.article_category("young-onset PD")=="early_onset"
    assert m.article_category("RBD")=="prodromal"
    assert m.classify_evidence("transgenic mice",[])=="animal"
    assert m.classify_evidence("x",["Randomized Controlled Trial"])=="clinical"


@pytest.mark.parametrize("criteria,p,expected",[
    ("Diagnosis of PD",{},"check_with_team"),
    ("PD\nExclusion Criteria: prior DBS",{"age":60,"dbs":True},"likely_excluded"),
    ("PD, de novo only",{"age":60,"on_levodopa":True},"likely_excluded"),
    ("PD and LRRK2 mutation",{"age":60,"genetics":["LRRK2"]},"likely_eligible"),
    ("PD and LRRK2 mutation",{"age":60,"genetics":["unknown"]},"check_with_team"),
    ("Hoehn & Yahr stage 1 to 3",{"age":60,"hoehn_yahr":4},"likely_excluded"),
    ("Motor fluctuations required",{"age":60,"motor_fluctuations":False},"likely_excluded"),
    ("PD diagnosed within 5 years",{"age":60,"diagnosis_year":1980},"likely_excluded"),
])
def test_personal_fit(criteria,p,expected):
    fit,reasons=m.trial_fit(Trial("NCT1",eligibility=criteria,min_age="18 Years"),p)
    assert fit==expected and reasons[-1]["criterion"]


@pytest.mark.parametrize("result,outcome",[("No significant benefit.","negative"),("Significantly improved motor scores.","positive"),
    ("Well tolerated.","safety"),("Significantly improved scores. No significant benefit on gait.","mixed"),("A future study is planned.","unclear")])
def test_outcomes(result,outcome):
    a=Article("a",abstract=result,pub_types=["Clinical Trial"])
    m.classify_article(a)
    assert a.outcome==outcome and (outcome=="unclear" or a.outcome_text)


def test_merge_doi_then_pmid():
    from pdnav.pipeline import save_article
    from pdnav.storage import Store
    store=Store(":memory:")
    save_article(store,Article("doi:abc",doi="abc",abstract="long abstract"))
    save_article(store,Article("pmid:1",pmid="1",doi="ABC"))
    assert store.stats()["articles"]==1 and store.get_article("pmid:1").abstract=="long abstract"
