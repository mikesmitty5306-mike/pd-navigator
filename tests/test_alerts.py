from datetime import datetime, timedelta, timezone

from test_sources import study

from pdnav import alerts, config, pipeline
from pdnav.refresh import file_lock, refresh
from pdnav.storage import Store

NOW = datetime(2026, 3, 10, 12, tzinfo=timezone.utc)
P = dict(
    home_city="Boston, US", max_distance=70, distance_unit="mi", age=61, treating_neurologist="Secret Doctor"
)


class Fake:
    name = "fake"

    def __init__(self):
        self.messages = []

    def send(self, title, message):
        self.messages.append((title, message))


def seeded():
    s = Store(":memory:")
    t = study()
    t.status = "NOT_YET_RECRUITING"
    t.locations[1]["status"] = "NOT_YET_RECRUITING"
    pipeline.save_trial(s, t, P)
    alerts.observe(s, P, NOW)
    return s, t


def test_transition_site_dedup_privacy():
    s, t = seeded()
    t.status = "RECRUITING"
    t.locations[1]["status"] = "RECRUITING"
    pipeline.save_trial(s, t, P)
    alerts.observe(s, P, NOW)
    f = Fake()
    for _ in range(2):
        alerts.observe(s, P, NOW)
        alerts.deliver(s, P, NOW, f)
    assert [r[0] for r in s.conn.execute("SELECT kind FROM trial_events ORDER BY kind")] == [
        "nearby site recruiting",
        "status changed",
    ]
    assert len(f.messages) == 1
    text = f.messages[0][1]
    assert "Near Clinic" not in text and " mi)" not in text
    assert "not yet recruiting → recruiting" in text.splitlines()[0]
    from json import dumps

    sensitive = {
        "kind": "nearby site recruiting",
        "nct": t.nct_id,
        "details": dumps({"nearest": {"site": "Dr Jones Parkinson Center", "unit": "mi", "distance": 7}}),
    }
    assert "7 mi" not in alerts.event_message(sensitive)
    assert "Jones" not in alerts.event_message(sensitive)
    for private in ("Parkinson", "Secret Doctor", "Boston", "61 years", "profile.toml"):
        assert private not in text


def test_quiet_hours_and_cap():
    s, t = seeded()
    f = Fake()
    for i, nct in enumerate(["NCT11111111", "NCT22222222", "NCT33333333", "NCT44444444"]):
        t.nct_id = nct
        pipeline.save_trial(s, t, P)
        alerts.observe(s, P, NOW)
        if i == 0:
            alerts.deliver(s, P, NOW.replace(hour=22), f)
            assert not f.messages
        alerts.deliver(s, P, NOW, f)
    assert len(f.messages) == 3
    assert s.conn.execute("SELECT count(*) FROM trial_events WHERE state='digest'").fetchone()[0] == 1


def test_watch_results_and_fit_change():
    s, t = seeded()
    alerts.watch_trial(s, t.nct_id)
    t.has_results = True
    t.min_age = "70 Years"
    pipeline.save_trial(s, t, P)
    alerts.observe(s, P, NOW)
    assert {"results posted", "eligibility changed"} == {
        r[0] for r in s.conn.execute("SELECT kind FROM trial_events")
    }
    t.sponsor = "Updated sponsor"
    pipeline.save_trial(s, t, P)
    alerts.observe(s, P, NOW)
    assert s.conn.execute("SELECT count(*) FROM trial_events WHERE kind='record updated'").fetchone()[0] == 1


def test_digest_and_pause():
    s, t = seeded()
    f = Fake()
    alerts.set_value(s, "last_digest", (NOW - timedelta(days=8)).isoformat())
    s.conn.execute(
        "INSERT INTO digest_items VALUES ('paper','A human result · https://example.org',?,'queued')",
        (NOW.isoformat(),),
    )
    alerts.set_value(s, "paused", "1")
    alerts.deliver(s, P, NOW, f)
    assert not f.messages
    alerts.set_value(s, "paused", "0")
    alerts.deliver(s, P, NOW, f)
    alerts.deliver(s, P, NOW, f)
    assert len(f.messages) == 1 and f.messages[0][0] == "Research digest"


def test_refresh_overlap_watermarks_and_failure(tmp_path, monkeypatch):
    s = Store(tmp_path / "db")
    monkeypatch.setattr(config, "EXPORT_PATH", tmp_path / "snapshot.html")
    calls = []
    for name in pipeline.ALL_SOURCES:

        def search(since=None, max_results=None, source=name):
            calls.append((source, since))
            if source == "pubmed":
                raise ValueError("fixture outage")
            return [study()] if source == "clinicaltrials" else []

        monkeypatch.setattr(getattr(pipeline, name), "search", search)
    f = Fake()
    with file_lock(str(tmp_path / "db") + ".lock"):
        refresh(s, NOW, f)
        assert not calls
    refresh(s, NOW, f)
    refresh(s, NOW + timedelta(hours=1), f)
    assert len(calls) == 6 and not f.messages
    assert calls[-1][1] is not None and calls[-2][1] is None
    assert not s.conn.execute("SELECT 1 FROM ingest_state WHERE source='pubmed'").fetchone()
    assert s.recent_runs(4)[-1]["source"] == "refresh"
    assert config.EXPORT_PATH.exists()


def test_secret_setup_preserves_profile(tmp_path, monkeypatch):
    path = tmp_path / "profile.toml"
    path.write_text('age = "unknown"\n')
    monkeypatch.setattr(config, "PROFILE_PATH", path)
    a = alerts.ensure_topic()
    assert a == alerts.ensure_topic() and a["age"] == "unknown" and len(a["ntfy_topic"]) >= 32
    assert "image/svg+xml" in alerts.setup_info()["image"]


def test_research_digest_excludes_baseline_and_is_idempotent():
    from pdnav.models import Article

    s = Store(":memory:")
    alerts.init(s)
    a = Article(
        "old", title="Study", abstract="Significantly improved motor scores.", pub_types=["Clinical Trial"]
    )
    pipeline.save_article(s, a)
    now = datetime.now().astimezone()
    alerts.research(s, [], now)
    a.uid = "new"
    pipeline.save_article(s, a)
    alerts.research(s, [], now)
    alerts.research(s, [], now)
    assert [r[0] for r in s.conn.execute("SELECT id FROM digest_items")] == ["article:new"]


def test_cold_start_with_nearby_trial_creates_single_event():
    s = Store(":memory:")
    alerts.observe(s, P, NOW)
    pipeline.save_trial(s, study(), P)
    alerts.observe(s, P, NOW)
    alerts.observe(s, P, NOW)
    assert [r[0] for r in s.conn.execute("SELECT kind FROM trial_events")] == ["new study"]


def test_radius_change_is_not_a_new_site():
    s, t = seeded()
    t.locations[1]["status"] = "RECRUITING"
    pipeline.save_trial(s, t, P)
    alerts.observe(s, dict(P, home_city="Tokyo, JP"), NOW)
    alerts.observe(s, P, NOW)
    assert not s.conn.execute("SELECT 1 FROM trial_events WHERE kind='nearby site recruiting'").fetchone()


def test_watched_study_outside_finder(monkeypatch):
    from pdnav.sources import clinicaltrials

    s = Store(":memory:")
    t = study()
    t.status = "NOT_YET_RECRUITING"
    alerts.watch_trial(s, t.nct_id)
    monkeypatch.setattr(clinicaltrials, "fetch", lambda nct: t)
    assert alerts.update_missing_watches(s) == []
    alerts.observe(s, P, NOW)
    t.has_results = True
    alerts.update_missing_watches(s)
    alerts.observe(s, P, NOW)
    assert s.conn.execute("SELECT 1 FROM trial_events WHERE kind='results posted'").fetchone()
    assert s.stats()["trials"] == 0


def test_old_digest_and_baseline_use_named_stages():
    store, _ = seeded()
    alerts.set_value(store, "grade_baseline", '{"cell":"C"}')
    row = dict(id="cell", name="Cell replacement", stage="Early human testing")
    alerts.research(store, [row], NOW)
    assert not store.conn.execute("SELECT body FROM digest_items").fetchall()
    row["stage"] = "Being tested in people"
    alerts.research(store, [row], NOW)
    (message,) = store.conn.execute("SELECT body FROM digest_items").fetchone()
    assert "Early human testing → Being tested in people" in message and message.endswith("/#research")
    assert alerts.digest_text("Cell replacement · C → B · https://example.org/#grades") == (
        "Cell replacement · Early human testing → Being tested in people · https://example.org/#research"
    )
