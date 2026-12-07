"""GitHub refresh. Only public source state is persisted in the Actions cache."""

import json
import os
from datetime import datetime
from urllib.parse import urlsplit

from . import alerts, config, pipeline
from .export import export
from .mechanisms import trial_fit
from .models import Trial
from .refresh import refresh_sources, taxonomy_signature


def push_channel():
    topic = os.getenv("NTFY_TOPIC")
    if not topic:
        raise ValueError("NTFY_TOPIC is missing.")
    server = os.getenv("NTFY_SERVER") or "https://ntfy.sh"
    if urlsplit(server).scheme != "https":
        raise ValueError("NTFY_SERVER requires HTTPS.")
    return alerts.Ntfy({"ntfy_topic": topic}, server=server)


def changed_match(store, profile):
    # Compare only changed registry records. Both sides use today's profile,
    # so editing a secret cannot manufacture a registry change.
    rows = store.conn.execute("""SELECT t.data, b.data FROM trials t
        LEFT JOIN registry_before b USING(nct_id) WHERE t.data IS NOT b.data""")

    def snapshot(blob):
        t = Trial.from_dict(json.loads(blob))
        t.fit, _ = trial_fit(t, profile)
        return alerts.trial_snapshot(t, profile)

    for current, old in rows:
        if alerts.event_kinds(snapshot(old) if old else None, snapshot(current), False):
            return True
    return False


def refresh_public(store):
    # Keep the public before-image across partial ingests for a later retry.
    # The release seed deliberately omits this transient table.
    store.conn.execute("CREATE TABLE IF NOT EXISTS registry_before AS SELECT nct_id,data FROM trials")
    store.conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS registry_before_id ON registry_before(nct_id)")
    store.commit()
    previous = {r["source"]: dict(r) for r in store.conn.execute("SELECT * FROM ingest_state")}
    _, errors = refresh_sources(store, previous, datetime.now().astimezone())
    if errors:
        raise SystemExit("Source refresh incomplete. See source logs.")
    signature = taxonomy_signature()
    if alerts.setting(store, "taxonomy_signature") != signature:
        pipeline.retag(store)
        alerts.set_value(store, "taxonomy_signature", signature)
        store.commit()
    send = False
    if os.getenv("NTFY_TOPIC") and config.PROFILE_PATH.is_file():
        try:
            channel = push_channel()
            profile = config.profile()
            if not profile:
                raise ValueError("Empty profile")
            send = changed_match(store, profile)
        except Exception:
            raise SystemExit("Alert configuration could not be used. Check repository secrets.") from None
    else:
        print("::warning::Alerts disabled. Set PROFILE_TOML and NTFY_TOPIC to enable matching.")
    store.conn.execute("DROP TABLE registry_before")
    store.commit()
    if send:
        try:
            channel.send("Trial Navigator", "A study update is available. Open Trial Navigator to review it.")
        except Exception:
            raise SystemExit("ntfy delivery could not be confirmed. Check notification settings.") from None
    export(store)


def test_push():
    try:
        push_channel().send("Trial Navigator test", "Your test notification arrived.")
    except Exception:
        raise SystemExit("Test delivery could not be confirmed. Check the ntfy secrets.") from None


if __name__ == "__main__":
    test_push()
