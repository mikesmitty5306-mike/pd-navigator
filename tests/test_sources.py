import json
from datetime import date
from pathlib import Path
from pdnav.sources import clinicaltrials, europepmc, pubmed
from pdnav.models import Trial
from pdnav.screen import relevant

FIX = Path(__file__).parent / "fixtures"


def study():
    return clinicaltrials.parse_study(json.loads((FIX / "registry.json").read_text()))


def test_pubmed_parse():
    a, = pubmed.parse_efetch((FIX / "pubmed.xml").read_bytes())
    assert (a.uid,a.year,a.doi) == ("pmid:111",2024,"10.1/ABC")
    assert "genetic PD" in a.title and a.abstract.startswith("BACKGROUND:") and a.authors == ["Doe J"]


def test_europepmc_preprint_parse(monkeypatch):
    monkeypatch.setattr(europepmc,"get_json",lambda *args:json.loads((FIX/"epmc.json").read_text()))
    a, = europepmc.search()
    assert a.is_preprint and a.uid=="doi:10.2/x" and a.title=="x PD" and a.authors==["A B","C D"]


def test_unrelated_trials_dropped():
    assert relevant(study())
    assert not relevant(Trial("NCT1",title="PD research",conditions=["Parkinson Disease"],
                              eligibility="Inclusion Criteria: PSP\nExclusion Criteria: Parkinson Disease"))


def test_windows(monkeypatch):
    monkeypatch.setattr(pubmed,"_esearch",lambda q,a,b:{"count":9001 if a!=b else 1,"day":a})
    assert len(list(pubmed._windows("pd",date(2020,1,1),date(2020,1,2))))==2


def test_registry_update_query(monkeypatch):
    calls=[]
    monkeypatch.setattr(clinicaltrials,"get_json",lambda u,p:calls.append(p) or {"studies":[]})
    list(clinicaltrials.search(since=date(2025,1,2)))
    assert calls[0]["filter.advanced"]=="AREA[LastUpdatePostDate]RANGE[2025-01-02,MAX]"
