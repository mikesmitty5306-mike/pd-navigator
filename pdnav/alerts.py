"""Local watchlist, durable change events and privacy-preserving delivery."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import secrets
import smtplib
import ssl
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from itertools import chain
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import qrcode
from qrcode.image.svg import SvgPathImage

from . import analysis, config
from .models import Trial
from .places import locate

SCHEMA = """
CREATE TABLE IF NOT EXISTS watchlist (nct TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS watched_registry (nct TEXT PRIMARY KEY,data TEXT);
CREATE TABLE IF NOT EXISTS trial_snapshots (nct TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trial_events (
 id TEXT PRIMARY KEY,nct TEXT,kind TEXT,details TEXT,created TEXT,state TEXT DEFAULT 'queued');
CREATE INDEX IF NOT EXISTS events_state ON trial_events(state);
CREATE TABLE IF NOT EXISTS seen_results (id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS digest_items (id TEXT PRIMARY KEY,body TEXT,created TEXT,state TEXT DEFAULT 'queued');
CREATE TABLE IF NOT EXISTS notify_log (id INTEGER PRIMARY KEY,channel TEXT,created TEXT,kind TEXT,state TEXT,message TEXT);
"""


def init(store):
    store.conn.executescript(SCHEMA)


def setting(store, key, default=None):
    r = store.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def set_value(store, key, value):
    store.conn.execute(
        "INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def watch_trial(store, nct):
    if not re.fullmatch(r"NCT\d{8}", nct):
        raise ValueError("Use an NCT number followed by eight digits.")
    init(store)
    store.conn.execute("INSERT OR IGNORE INTO watchlist VALUES (?)", (nct,))
    store.commit()


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def trial_snapshot(t, profile, watched=False):
    coord = locate(profile.get("home_city"))
    sites = analysis.sites(t, *(coord or (None, None)), open_only=False)
    limit = profile.get("max_distance")
    unit = "km" if profile.get("distance_unit") == "km" else "mi"
    scale = 1 if unit == "km" else 1.609344
    near = {}
    site_statuses = {}
    for site in sites:
        key = " · ".join(str(site.get(k) or "") for k in ("facility", "city", "country"))
        site_statuses[key] = site.get("status") or t.status
        km = site.get("distance_km")
        if km is None or not config.known(limit) or km > float(limit) * scale:
            continue
        near[key] = dict(
            site=site.get("facility") or site.get("city") or "Study site",
            distance=round(km / scale, 1),
            unit=unit,
            status=site.get("status") or t.status,
        )
    nearest = next(iter(near.values()), None)
    if not nearest and sites:
        site = sites[0]
        nearest = dict(
            site=site.get("facility") or site.get("city") or "Study site",
            distance=round(site["distance_km"] / scale, 1) if "distance_km" in site else None,
            unit=unit,
        )
    record = t.to_dict()
    for k in ("fit", "fit_reasons"):
        record.pop(k)
    return dict(
        nct=t.nct_id,
        title=t.title,
        status=t.status,
        stopped=t.why_stopped,
        results=t.has_results,
        criteria=fingerprint([t.eligibility, t.min_age, t.max_age, t.sex]),
        fit=t.fit,
        near=near,
        site_statuses=site_statuses,
        record=record if watched else None,
        nearest=nearest,
        revision=fingerprint(record),
        updated=t.last_update,
    )


def event_kinds(old, new, watched):
    matching = new["fit"] != "likely_excluded" and bool(new["near"])
    if old is None:
        return ["new study"] if watched or matching else []
    kinds = []
    if watched or matching or old["fit"] != "likely_excluded" and old["near"]:
        if new["status"] != old["status"]:
            kinds.append("status changed")
        if any(
            s["status"] == "RECRUITING" and old.get("site_statuses", {}).get(k) != "RECRUITING"
            for k, s in new["near"].items()
        ):
            kinds.append("nearby site recruiting")
        if old["criteria"] != new["criteria"] and old["fit"] != new["fit"]:
            kinds.append("eligibility changed")
    if watched and new["results"] and not old["results"]:
        kinds.append("results posted")
    if watched and not kinds and old["revision"] != new["revision"]:
        kinds.append("record updated")
    return kinds


def update_missing_watches(store):
    """A watched NCT remains observable if it leaves the condition query."""
    from .mechanisms import trial_fit
    from .sources.clinicaltrials import fetch

    failures = []
    for (nct,) in store.conn.execute(
        "SELECT nct FROM watchlist WHERE nct NOT IN (SELECT nct_id FROM trials)"
    ):
        try:
            t = fetch(nct)
            t.fit, t.fit_reasons = trial_fit(t)
            store.conn.execute(
                "INSERT OR REPLACE INTO watched_registry VALUES (?,?)", (nct, json.dumps(t.to_dict()))
            )
        except Exception as exc:
            failures.append(f"{nct} · {type(exc).__name__}")
    store.commit()
    return failures


def observe(store, profile=None, now=None):
    init(store)
    stamp = (now or datetime.now().astimezone()).isoformat()
    profile = config.profile() if profile is None else profile
    baseline = setting(store, "baseline") is None
    watched = {r[0] for r in store.conn.execute("SELECT nct FROM watchlist")}
    previous = {r[0]: json.loads(r[1]) for r in store.conn.execute("SELECT nct,data FROM trial_snapshots")}
    extras = (
        Trial.from_dict(json.loads(row[0]))
        for row in store.conn.execute(
            "SELECT data FROM watched_registry WHERE nct NOT IN (SELECT nct_id FROM trials)"
        )
    )
    for t in chain(store.iter_trials(), extras):
        new = trial_snapshot(t, profile, t.nct_id in watched)
        old = previous.pop(t.nct_id, None)
        if old == new:
            continue
        for kind in [] if baseline else event_kinds(old, new, t.nct_id in watched):
            details = dict(
                title=t.title,
                acronym=t.acronym,
                status=t.status,
                prior=old["status"] if old else None,
                stopped=t.why_stopped,
                nearest=new["nearest"],
                fit=t.fit,
                old_fit=old["fit"] if old else None,
            )
            if old and old.get("record") and new.get("record"):
                details["changes"] = {
                    k: {"before": old["record"].get(k), "after": v}
                    for k, v in new["record"].items()
                    if v != old["record"].get(k)
                }
            if kind == "nearby site recruiting":
                newly = [
                    site
                    for k, site in new["near"].items()
                    if site["status"] == "RECRUITING"
                    and (old or {}).get("site_statuses", {}).get(k) != "RECRUITING"
                ]
                details["opened"] = newly
            key = fingerprint([t.nct_id, kind, new["revision"], details])
            store.conn.execute(
                "INSERT OR IGNORE INTO trial_events(id,nct,kind,details,created) VALUES (?,?,?,?,?)",
                (key, t.nct_id, kind, json.dumps(details), stamp),
            )
        store.conn.execute("INSERT OR REPLACE INTO trial_snapshots VALUES (?,?)", (t.nct_id, json.dumps(new)))
    for nct, old in previous.items():
        if nct in watched:
            store.conn.execute(
                "INSERT OR IGNORE INTO trial_events(id,nct,kind,details,created) VALUES (?,?,?,?,?)",
                (
                    fingerprint([nct, "removed", old["revision"]]),
                    nct,
                    "left directory",
                    json.dumps(old),
                    stamp,
                ),
            )
        store.conn.execute("DELETE FROM trial_snapshots WHERE nct=?", (nct,))
    set_value(store, "baseline", stamp)
    store.commit()


# Stored digests and baselines from earlier versions use single-letter stages.
LEGACY_STAGES = {
    "A": analysis.ENCOURAGING,
    "B": analysis.TESTING_IN_PEOPLE,
    "C": analysis.EARLY_HUMAN,
    "D": analysis.EARLY_RESEARCH,
    "n/a": None,
}


def digest_text(body):
    match = re.fullmatch(r"(.+) · ([A-D]) → ([A-D]) · (.+)/#grades", body)
    if match:
        name, previous, current, url = match.groups()
        return f"{name} · {LEGACY_STAGES[previous]} → {LEGACY_STAGES[current]} · {url}/#research"
    return body


def research(store, mechanisms, now):
    stamp = now.isoformat()
    since = setting(store, "research_since")
    if not since:
        store.conn.execute(
            "INSERT OR IGNORE INTO seen_results SELECT uid FROM articles WHERE evidence='clinical' AND outcome!='unclear'"
        )
    if since:
        for uid, blob in store.conn.execute(
            "SELECT uid,data FROM articles WHERE updated_at>=? AND evidence='clinical' AND outcome!='unclear'",
            (since,),
        ):
            from .models import Article

            if not store.conn.execute("INSERT OR IGNORE INTO seen_results VALUES (?)", (uid,)).rowcount:
                continue
            a = Article.from_dict(json.loads(blob))
            store.conn.execute(
                "INSERT OR IGNORE INTO digest_items(id,body,created) VALUES (?,?,?)",
                ("article:" + uid, a.title + " · " + (a.url or ""), stamp),
            )
    baseline = setting(store, "stage_baseline")
    old = (
        json.loads(baseline)
        if baseline
        else {
            mid: LEGACY_STAGES[value]
            for mid, value in json.loads(setting(store, "grade_baseline", "{}")).items()
            if value in LEGACY_STAGES
        }
    )
    current = {g["id"]: g["stage"] for g in mechanisms}
    for g in mechanisms:
        if g["id"] in old and old[g["id"]] != g["stage"]:
            store.conn.execute(
                "INSERT OR IGNORE INTO digest_items(id,body,created) VALUES (?,?,?)",
                (
                    fingerprint([g["id"], old[g["id"]], g["stage"], stamp]),
                    f"{g['name']} · {old[g['id']]} → {g['stage']} · {app_url()}/#research",
                    stamp,
                ),
            )
    set_value(store, "stage_baseline", json.dumps(current))
    set_value(
        store,
        "research_since",
        now.astimezone(timezone.utc).isoformat(timespec="seconds"),
    )
    if not setting(store, "last_digest"):
        set_value(store, "last_digest", stamp)
    store.commit()


def app_url():
    return os.getenv("PDNAV_APP_URL", "http://127.0.0.1:5000").rstrip("/")


class Notifier(Protocol):
    name: str

    def send(self, title: str, message: str) -> None: ...


class Ntfy:
    name = "ntfy"

    def __init__(self, profile, *, server=None):
        self.url = topic_url(profile, server)

    def send(self, title, message):
        headers = {"Title": title, "Content-Type": "text/plain; charset=utf-8"}
        if os.getenv("NTFY_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["NTFY_TOKEN"]
        req = urllib.request.Request(self.url, data=message.encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=15) as response:
            response.read()


class Email:
    name = "email"

    def send(self, title, message):
        mail = EmailMessage()
        mail["From"] = os.environ["SMTP_FROM"]
        mail["To"] = os.environ["SMTP_TO"]
        mail["Subject"] = title
        mail.set_content(message + "\n\nUnsubscribe: run python -m pdnav notify pause on your navigator.")
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(mail)


def topic_url(p, server=None):
    base = (server or os.getenv("NTFY_URL", "https://ntfy.sh")).rstrip("/")
    topic = p.get("ntfy_topic", "")
    min_length = 1 if server else 20
    if not re.fullmatch(rf"[A-Za-z0-9_-]{{{min_length},100}}", topic):
        raise ValueError("Run notify setup to create a private topic.")
    if urlsplit(base).scheme not in ("http", "https"):
        raise ValueError("Invalid ntfy base URL")
    return base + "/" + topic


def quiet(now, start, end):
    t = now.strftime("%H:%M")
    return (t >= start or t < end) if start > end else start <= t < end


def event_message(row):
    d = json.loads(row["details"])
    # Keep free-form titles, criteria, contacts and whyStopped off the lock screen.
    nct = row["nct"]
    reason = row["kind"]
    if reason == "status changed":
        reason = f"{d['prior'].replace('_', ' ').lower()} → {d['status'].replace('_', ' ').lower()}"
    # A free-text title can reveal a condition or genotype on a locked phone.
    acronym = d.get("acronym", "")
    safe_acronym = re.fullmatch(r"[A-Z][A-Z0-9-]{1,14}", acronym) and not re.search(
        r"PD|PARK|LRRK|GBA|SNCA|PRKN|PINK|DBS|HYPO|RBD", acronym
    )
    short = (acronym + " · ") if safe_acronym else "Study "
    if d.get("stopped") and reason.endswith(("terminated", "withdrawn", "suspended")):
        stop = analysis.adverse_stop(d["stopped"])
        if stop:
            reason += f" ({stop})"
    return f"{short}{nct} · {reason}\n{app_url()}/trials/{nct}\nhttps://clinicaltrials.gov/study/{nct}"


def deliver(store, profile=None, now=None, notifier=None, digest_notifier=None):
    init(store)
    p = config.profile() if profile is None else profile
    now = now or datetime.now().astimezone()
    if setting(store, "paused") == "1" or quiet(
        now, p.get("quiet_start", "21:00"), p.get("quiet_end", "08:00")
    ):
        return
    push = notifier or (Ntfy(p) if p.get("ntfy_topic") else None)
    digest = digest_notifier or (Email() if os.getenv("SMTP_HOST") else push)
    used = store.conn.execute(
        "SELECT count(*) FROM notify_log WHERE channel!='email' AND substr(created,1,10)=? AND state IN ('sent','reserved','uncertain')",
        (now.date().isoformat(),),
    ).fetchone()[0]
    rows = list(
        store.conn.execute(
            """SELECT * FROM trial_events WHERE state='queued'
            ORDER BY (kind='status changed' AND json_extract(details,'$.prior')='NOT_YET_RECRUITING'
                      AND json_extract(details,'$.status')='RECRUITING') DESC, created, id"""
        )
    )

    def send(channel, title, message, kind, items):
        # Reserve before external I/O. An ambiguous delivery cannot produce a duplicate.
        log = store.conn.execute(
            "INSERT INTO notify_log(channel,created,kind,state,message) VALUES (?,?,?,'reserved',?)",
            (channel.name, now.isoformat(), kind, message),
        ).lastrowid
        for table, row in items:
            store.conn.execute(f"UPDATE {table} SET state='reserved' WHERE id=?", (row["id"],))
        store.commit()
        try:
            channel.send(title, message)
            state = "sent"
        except Exception as exc:
            state = "uncertain"
            set_value(store, "notify_error", type(exc).__name__)
        for table, row in items:
            store.conn.execute(f"UPDATE {table} SET state=? WHERE id=?", (state, row["id"]))
        store.conn.execute("UPDATE notify_log SET state=? WHERE id=?", (state, log))
        store.commit()

    if rows and used < 3 and push:
        included = []
        lines = []
        for row in rows:
            body = event_message(row)
            if len(("\n\n".join(lines + [body])).encode()) > 3600:
                break
            lines.append(body)
            included.append(("trial_events", row))
        if included:
            send(push, "Study updates", "\n\n".join(lines), "trial events", included)
            used += 1
    store.conn.execute(
        "UPDATE trial_events SET state='digest' WHERE state='queued' AND ?", (bool(push or digest),)
    )
    store.commit()
    last = datetime.fromisoformat(setting(store, "last_digest", now.isoformat()))
    interval = 1 if p.get("digest_frequency") == "daily" else 7
    if not digest or now - last < timedelta(days=interval) or digest.name != "email" and used >= 3:
        return
    batch = [
        ("trial_events", r) for r in store.conn.execute("SELECT * FROM trial_events WHERE state='digest'")
    ]
    batch += [
        ("digest_items", r) for r in store.conn.execute("SELECT * FROM digest_items WHERE state='queued'")
    ]
    if batch:
        lines = [
            event_message(r) if table == "trial_events" else digest_text(r["body"]) for table, r in batch
        ]
        message = "\n\n".join(lines)
        if digest.name != "email":
            message = (
                f"{len(lines)} updates in your research digest. Read the full digest at {app_url()}/digest"
            )
        send(digest, "Research digest", message, "digest", batch)
    set_value(store, "last_digest", now.isoformat())
    store.commit()


def ensure_topic():
    from .refresh import file_lock

    with file_lock(str(config.PROFILE_PATH) + ".lock") as acquired:
        if not acquired:
            raise ValueError("Phone setup is already open. Reload the setup page.")
        return _ensure_topic_locked()


def _ensure_topic_locked():
    p = config.profile()
    if p.get("ntfy_topic"):
        return p
    path = Path(config.PROFILE_PATH)
    topic = secrets.token_urlsafe(32)
    old = path.read_text() if path.exists() else ""
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        f.write(f'ntfy_topic = "{topic}"\n' + old)
    try:
        os.replace(f.name, path)
    except OSError as exc:
        import errno

        if exc.errno != errno.EBUSY:
            Path(f.name).unlink(missing_ok=True)
            raise
        # A Docker bind-mounted file cannot be replaced. Append the root key
        # directly for the single-table profile used by the Compose template.
        Path(f.name).unlink(missing_ok=True)
        if any(line.lstrip().startswith("[") for line in old.splitlines()):
            raise ValueError("Create the topic on the host before mounting a multi-table profile") from exc
        with path.open("a") as profile_file:
            profile_file.write(f'\nntfy_topic = "{topic}"\n')
            profile_file.flush()
            os.fsync(profile_file.fileno())
    return config.profile()


def qr(profile):
    url = topic_url(profile)
    q = qrcode.QRCode(border=4)
    q.add_data("ntfy://" + url.split("://", 1)[1] + ("?secure=false" if url.startswith("http:") else ""))
    q.make(fit=True)
    return q


def setup_info():
    p = config.profile()
    if not p.get("ntfy_topic"):
        return dict(topic=None, image=None)
    buf = io.BytesIO()
    qr(p).make_image(image_factory=SvgPathImage).save(buf)
    return dict(
        topic=topic_url(p), image="data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()
    )


def command(store, a):
    init(store)
    if a.command == "watch":
        watch_trial(store, a.nct_id.upper())
        print("Watching", a.nct_id.upper())
    elif a.action in ("pause", "resume"):
        set_value(store, "paused", int(a.action == "pause"))
        store.commit()
        print("Notifications", a.action)
    elif a.action == "log":
        for r in store.conn.execute("SELECT * FROM notify_log ORDER BY id DESC LIMIT 100"):
            print(dict(r))
    else:
        p = ensure_topic() if a.action == "setup" else config.profile()
        if a.action == "setup":
            qr(p).print_ascii(invert=True)
            print(
                "Install ntfy, scan with your phone camera, then tap Subscribe. Local QR page: "
                + app_url()
                + "/setup"
            )
            input("Press Enter after subscribing. ")
        test_delivery(store)
        if a.action == "setup":
            answer = input("Did you get it? y/n ").strip().lower()
            print(
                "Setup complete."
                if answer.startswith("y")
                else "Open the subscribed topic, check phone notification permissions, then run notify test."
            )


def test_delivery(store):
    init(store)
    Ntfy(config.profile()).send("Navigator test", "Your phone is connected.")
    store.conn.execute(
        "INSERT INTO notify_log(channel,created,kind,state,message) VALUES ('ntfy',?,'test','sent','Phone connection test')",
        (datetime.now().astimezone().isoformat(),),
    )
    store.commit()
