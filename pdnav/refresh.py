"""One recoverable hourly job shared by all scheduler backends."""

import hashlib
import os
import subprocess
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from . import alerts, analysis, config, pipeline
from .export import export


@contextmanager
def file_lock(path):
    """OS lock ownership ends automatically if the process dies."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt

                if path.stat().st_size == 0:
                    f.write(b"0")
                    f.flush()
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, OSError):
            yield False
            return
        try:
            yield True
        finally:
            if os.name == "nt":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)


def taxonomy_signature():
    names = ["mechanisms.py", "screen.py", "pipeline.py"]
    return hashlib.sha256(b"".join(Path(__file__).with_name(n).read_bytes() for n in names)).hexdigest()


def signatures(now):
    return (
        taxonomy_signature(),
        alerts.fingerprint([config.profile(), now.year]),
    )


def refresh_sources(store, previous, now):
    n = 0
    errors = []
    for source in pipeline.ALL_SOURCES:
        state = previous.get(source, {})
        since = date.fromisoformat(state["watermark"]) - timedelta(days=2) if state.get("watermark") else None
        due = (now.date() - timedelta(days=int(now.hour < 2))).isoformat()
        if source == "clinicaltrials" and (state.get("full_date") or "") < due:
            since = None
        n += pipeline.ingest(store, [source], since=since)[source]
        last = store.recent_runs(1)[0]
        if last["status"] == "error":
            errors.append(source + " · " + last["message"])
    return n, errors


def refresh(store, now=None, notifier=None):
    now = now or datetime.now().astimezone()
    db = store.conn.execute("PRAGMA database_list").fetchone()["file"]
    with file_lock(str(db or config.DB_PATH) + ".lock") as acquired:
        if not acquired:
            print("Another refresh holds the lock.")
            return
        run = store.start_run("refresh")
        n = 0
        errors = []
        try:
            alerts.init(store)
            old = [dict(r) for r in store.conn.execute("SELECT * FROM ingest_state")]
            previous = {r["source"]: r for r in old}
            if alerts.setting(store, "baseline") is None:
                alerts.observe(store, now=now)
                alerts.research(store, [g.summary() for g in analysis.rank_mechanisms(store)], now)
            n, errors = refresh_sources(store, previous, now)
            taxonomy, profile = signatures(now)
            if alerts.setting(store, "taxonomy_signature") != taxonomy:
                pipeline.retag(store)
            elif alerts.setting(store, "profile_signature") != profile:
                for t in store.iter_trials():
                    pipeline.save_trial(store, t)
            alerts.set_value(store, "taxonomy_signature", taxonomy)
            alerts.set_value(store, "profile_signature", profile)
            store.commit()
            stages = [g.summary() for g in analysis.rank_mechanisms(store)]
            alerts.research(store, stages, now)
            errors.extend(alerts.update_missing_watches(store))
            alerts.observe(store, now=now)
            export(store)
            if config.PUBLISH_CMD:
                subprocess.run(config.PUBLISH_CMD, shell=True, check=True, cwd=config.APP_DIR, timeout=180)
            alerts.deliver(store, now=now, notifier=notifier)
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
        store.finish_run(run, n, "error" if errors else "ok", " | ".join(errors))
        print("Refresh finished.", " | ".join(errors))
