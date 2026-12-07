import base64
import gzip
import json
import os
import re
import subprocess
from datetime import date
from pathlib import Path

import pytest
from test_sources import study

from pdnav import alerts, config, hosted, pipeline, seed
from pdnav.export import export, public_trial, render
from pdnav.mechanisms import trial_fit
from pdnav.models import Trial
from pdnav.publication import assemble, check_database, public_files
from pdnav.storage import Store

ROOT = Path(__file__).resolve().parents[1]


def test_javascript_and_python_fit():
    # Cross each criterion with complete, contrary and incomplete profiles.
    criteria = [
        "",
        "PD\nExclusion Criteria: prior DBS",
        "PD without previous DBS",
        "Previous neurosurgery",
        "PD, de novo only",
        "not taking levodopa",
        "stable dose of oral levodopa",
        "with or without motor fluctuations",
        "motor fluctuations required",
        "without wearing-off",
        "GBA mutation",
        "PARK2 variant positive",
        "LRRK2 carrier",
        "may include SNCA carriers",
        "H & Y stage II through IV",
        "Hoehn & Yahr stage 2.5",
        "Hoehn stage 3 on medication",
        "Hoehn and Yahr",
        "Hoehn ≥ 3",
        "H&Y stage less than or equal to 2",
        "H&Y below 4",
        "Hoehn above 2",
        "MoCA screening",
        "PD diagnosed within the past 5 years",
        "disease duration more than 5 years",
        "diagnosed at least 5 years ago",
        "disease duration less than 3 years",
        "MMSE\nExclusion criteria： DBS",
    ]
    profiles = [
        {},
        dict(
            age=64,
            sex="MALE",
            diagnosis_year=2021,
            hoehn_yahr=2.5,
            dbs=True,
            on_levodopa=True,
            motor_fluctuations=True,
            genetics=["GBA1", "PRKN"],
        ),
        dict(
            age=17,
            sex="female",
            diagnosis_year=2024,
            hoehn_yahr=4,
            dbs=False,
            on_levodopa=False,
            motor_fluctuations=False,
            genetics=["LRRK2"],
        ),
        dict(age=20, genetics=["unknown"]),
        dict(age=81, genetics=[]),
        dict(age=45, genetics=["none"]),
    ]
    cases, expected = [], []
    for i, line in enumerate(criteria):
        for block in (line, "PD\nKey Exclusion Criteria\n" + line):
            t = Trial(
                "NCT1",
                eligibility=block,
                min_age=["18 Years", "6 Months", None][i % 3],
                max_age=["80 Years", None][i % 2],
                sex=["MALE", "ALL", "FEMALE"][i % 3],
            )
            for p in profiles:
                cases.append([public_trial(t, {}), p, 2026])
                fit, reasons = trial_fit(t, p, date(2026, 1, 1))
                expected.append(dict(fit=fit, reasons=reasons))
    js = """const fit = require('./pdnav/web/static/fit.js');
    const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
    process.stdout.write(JSON.stringify(cases.map(args => fit(...args))));"""
    out = subprocess.run(
        ["node", "-e", js], input=json.dumps(cases), text=True, cwd=ROOT, capture_output=True, check=True
    )
    assert json.loads(out.stdout) == expected


def inspect_public(root, markers=()):
    site, counts = root / "_site", root / "public-data"
    assert {p.name for p in site.iterdir()} == {"index.html"}
    assert {p.name for p in counts.iterdir()} == {"counts.json", "snapshot.json"}
    html = (site / "index.html").read_text()
    data = json.loads(re.search(r'id="data">(.*?)</script>', html, re.S)[1])
    records = gzip.decompress(base64.b64decode(data["records"])).decode()
    contents = [
        html,
        records,
        (counts / "counts.json").read_text(),
        gzip.decompress(base64.b64decode(data["places"])).decode(),
    ]
    contents.append((counts / "snapshot.json").read_text())
    assert all(str(value) not in text for value in markers for text in contents)
    assert "defaults" not in data and not data["watched"] and not data["private"]
    assert all(not {"fit", "fit_reasons", "reasons"} & r.keys() for r in json.loads(records))
    assert all("fit" not in r and "fit" not in r["parts"] for r in data["top"])
    assert set(json.loads(contents[2])) == {
        "articles",
        "genetic_articles",
        "preprints",
        "trials",
        "open_trials",
    }


def test_profile_cannot_change_published_bytes(tmp_path, monkeypatch):
    db = tmp_path / "db"
    store = Store(db)
    t = study()
    pipeline.save_trial(store, t, {})
    store.commit()

    def publish(root):
        root.mkdir()
        assemble(export(store, root / "dist/page.html"), root)

    blank, filled = tmp_path / "blank", tmp_path / "filled"
    publish(blank)
    # Distinct sentinels catch copying any raw field, including numbers. The byte
    # comparison also catches derived labels and ordinary values such as booleans.
    keys = ("sex", "home_city", "distance_unit", "treating_neurologist", "ntfy_topic")
    profile = {k: "profile-canary-" + k for k in keys}
    profile.update(
        age=9182736,
        diagnosis_year=9182737,
        max_distance=9182738,
        hoehn_yahr=9182739,
        genetics=["private-gene-canary"],
        dbs=True,
        on_levodopa=False,
        motor_fluctuations=True,
    )
    monkeypatch.setattr(config, "profile", lambda: profile)
    t.fit = "likely_excluded"
    t.fit_reasons = [dict(field="secret", criterion=profile["home_city"], decision=t.fit)]
    store.put_trial(t, store.tags_for("trial", t.nct_id))
    alerts.init(store)
    alerts.set_value(store, "notify_error", profile["ntfy_topic"])
    store.commit()
    publish(filled)
    markers = [v for v in profile.values() if isinstance(v, str) or type(v) is int] + profile["genetics"]
    inspect_public(filled, markers)
    for rel in ("_site/index.html", "public-data/counts.json", "public-data/snapshot.json"):
        assert (blank / rel).read_bytes() == (filled / rel).read_bytes()
    archive = tmp_path / "seed.gz"
    seed.build(db, archive)
    clean = tmp_path / "seed.sqlite3"
    clean.write_bytes(gzip.decompress(archive.read_bytes()))
    check_database(clean)
    assert all(str(v).encode() not in clean.read_bytes() for v in markers)
    store.close()


def test_trials_for_me_uses_only_browser_details_in_both_editions(tmp_path, monkeypatch):
    store = Store(tmp_path / "db")
    trial = study()
    trial.design["primaryPurpose"] = "TREATMENT"
    trial.fit = "likely_excluded"
    trial.fit_reasons = [dict(criterion="private-fit-canary")]
    store.put_trial(trial, {})
    monkeypatch.setattr(config, "profile", lambda: pytest.fail("Navigator read the private profile"))
    for local in (False, True):
        html = render(store, private=local)
        data = json.loads(re.search(r'id="data">(.*?)</script>', html, re.S)[1])
        (record,) = json.loads(gzip.decompress(base64.b64decode(data["records"])))
        (row,) = data["top"]
        assert 'id="personal"' in html and "defaults" not in data
        assert row["id"] == record["id"] == trial.nct_id
        assert "fit" not in row and "fit" not in row["parts"]
        assert not {"fit", "reasons", "fit_reasons"} & record.keys()
        assert record["criteria"] == trial.eligibility and "private-fit-canary" not in str(record)
    store.close()


def test_assembled_artifacts_when_present(monkeypatch):
    if not (ROOT / "_site").exists():
        # A source-only checkout exercises the same assembler in the fixture above.
        return
    inspect_public(ROOT)

    # Even for common values like an age, prove that the actual published bytes
    # are reproducible with access to the profile explicitly forbidden.
    def forbidden_profile():
        pytest.fail("Public rendering attempted to read a profile")

    monkeypatch.setattr(config, "profile", forbidden_profile)
    store = Store(os.getenv("PDNAV_DB_PATH", ROOT / "data/pdnav.sqlite3"), public=True)
    try:
        expected = render(store)
        for rel in ("_site/index.html", "dist/pd-navigator.html"):
            if (ROOT / rel).read_bytes() != expected.encode():
                pytest.fail(f"{rel} differs from anonymous render")
        for name, content in public_files(expected).items():
            if (ROOT / "public-data" / name).read_bytes() != content.encode():
                pytest.fail("Unexpected public data")
    finally:
        store.close()


def test_hosted_refresh_alerts_are_ephemeral(tmp_path, monkeypatch):
    store = Store(tmp_path / "db", public=True)
    t = study()
    t.status = "NOT_YET_RECRUITING"
    pipeline.save_trial(store, t)
    store.commit()
    config.PROFILE_PATH.write_text('home_city="Boston, US"\nmax_distance=70\nage=61\n')
    monkeypatch.setenv("NTFY_TOPIC", "test-topic-for-fixtures-only")
    monkeypatch.setattr(hosted, "export", lambda s: None)

    def update(*args):
        t.status = "RECRUITING"
        pipeline.save_trial(store, t)
        store.commit()
        return 1, []

    monkeypatch.setattr(hosted, "refresh_sources", update)
    messages = []
    monkeypatch.setattr(alerts.Ntfy, "send", lambda self, title, body: messages.append((title, body)))
    hosted.refresh_public(store)
    hosted.refresh_public(store)
    assert messages == [
        ("Trial Navigator", "A study update is available. Open Trial Navigator to review it.")
    ]
    check_database(tmp_path / "db")
    monkeypatch.delenv("NTFY_TOPIC")
    hosted.refresh_public(store)
    with pytest.raises(SystemExit):
        hosted.test_push()
    assert len(messages) == 1
    monkeypatch.setenv("NTFY_TOPIC", "test-topic-for-fixtures-only")
    hosted.test_push()
    assert len(messages) == 2
    assert not store.conn.execute("SELECT 1 FROM sqlite_master WHERE name='notify_log'").fetchone()
    store.close()


def test_partial_registry_refresh_retains_public_baseline(tmp_path, monkeypatch):
    store = Store(tmp_path / "db", public=True)
    t = study()
    t.status = "NOT_YET_RECRUITING"
    pipeline.save_trial(store, t)
    store.commit()
    config.PROFILE_PATH.write_text('home_city="Boston, US"\nmax_distance=70\nage=61\n')
    monkeypatch.setenv("NTFY_TOPIC", "test-topic-for-fixtures-only")
    calls = []
    monkeypatch.setattr(alerts.Ntfy, "send", lambda self, *message: calls.append(message))
    monkeypatch.setattr(hosted, "export", lambda s: None)

    def partial(*args):
        t.status = "RECRUITING"
        pipeline.save_trial(store, t)
        store.commit()
        return 1, ["incomplete"]

    monkeypatch.setattr(hosted, "refresh_sources", partial)
    with pytest.raises(SystemExit, match="incomplete"):
        hosted.refresh_public(store)
    assert not calls
    check_database(tmp_path / "db")
    store.close()
    resumed = Store(tmp_path / "db", public=True)
    monkeypatch.setattr(hosted, "refresh_sources", lambda *args: (0, []))
    hosted.refresh_public(resumed)
    hosted.refresh_public(resumed)
    assert len(calls) == 1
    resumed.close()
