"""Bounded portable snapshot. Profile values are only added to local Flask responses."""

import base64
import gzip
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from . import analysis, config, mechanisms
from .places import ASSETS

WEB = Path(__file__).parent / "web"
TOP_PAPERS = 6
TOP_TRIALS = 10
BUDGET = 3_000_000


def packed(value):
    return base64.b64encode(
        gzip.compress(
            json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), compresslevel=6, mtime=0
        )
    ).decode()


def public_trial(t, tags):
    return dict(
        id=t.nct_id,
        title=t.title,
        status=t.status,
        phase=t.phase_label,
        study=t.study_type,
        tags=tags,
        age=[analysis.parse_age_years(t.min_age), analysis.parse_age_years(t.max_age)],
        sex=t.sex,
        fit=t.fit,
        reasons=t.fit_reasons,
        sites=t.locations,
        contacts=t.central_contacts,
        criteria=t.eligibility,
        stopped=t.why_stopped,
        results=t.has_results,
        summary=t.summary,
        sponsor=t.sponsor,
        updated=t.last_update,
    )


def compact_trial(t, tags):
    row = public_trial(t, dict.fromkeys(tags, []))
    for key in ("criteria", "summary", "contacts", "reasons"):
        row.pop(key)
    row["sites"] = [{k: site.get(k) for k in ("country", "lat", "lon", "status")} for site in t.locations]
    return row


def snapshot(store, private=False):
    grades = [g.summary() for g in analysis.rank_mechanisms(store)]
    tags = store.all_tags("trial")
    trials = list(store.iter_trials())
    p = config.profile() if private else {}
    has_profile = private and any(
        config.known(p.get(k))
        for k in ("age", "sex", "diagnosis_year", "hoehn_yahr", "dbs", "on_levodopa", "motor_fluctuations")
    )
    has_profile = has_profile or private and any(config.known(v) for v in p.get("genetics", []))
    for t in trials:
        if has_profile:
            t.fit, t.fit_reasons = mechanisms.trial_fit(t, p)
        else:
            t.fit = "check_with_team"
    top = analysis.rank_trials(trials, tags, grades, False)
    ranking = {r["id"]: r["score"] for r in top}
    trials.sort(key=lambda t: (t.status != "RECRUITING", -ranking.get(t.nct_id, 0), t.nct_id))
    ids = set()
    for g in grades:
        papers = []
        for kind in ("clinical", "lab"):
            rows = store.conn.execute(
                """SELECT uid,matches FROM tags JOIN articles ON item_id=uid
                WHERE item_type='article' AND mechanism_id=? AND kind=?
                ORDER BY (outcome!='unclear') DESC,year DESC,cited_by DESC,uid LIMIT ?""",
                (g["id"], kind, TOP_PAPERS),
            )
            for uid, matches in rows:
                a = store.get_article(uid)
                papers.append(
                    dict(
                        title=a.title,
                        url=a.url,
                        year=a.year,
                        kind=kind,
                        outcome=a.outcome,
                        quote=a.outcome_text,
                        tags=json.loads(matches),
                        preprint=a.is_preprint,
                    )
                )
        g["papers"] = papers
        stops = g["trialRecord"]["stopped"]
        g["trialRecord"]["stopCount"] = len(stops)
        if not private:
            g["trialRecord"]["stopped"] = sorted(stops, key=lambda row: row["id"], reverse=True)[:TOP_TRIALS]
        group = [t for t in trials if g["id"] in tags.get(t.nct_id, ())]
        ids.update(t.nct_id for t in group[:TOP_TRIALS])
        ids.update(t.nct_id for t in [t for t in group if t.status != "RECRUITING"][:3])
    ids.update(r["id"] for r in top[:25])
    selected = [t for t in trials if private or t.nct_id in ids]
    for t in selected:
        if not has_profile:
            t.fit, t.fit_reasons = mechanisms.trial_fit(t, {}) if not private else ("check_with_team", [])
    rows = store.conn.execute("SELECT sources,count(*) FROM articles GROUP BY sources")
    funnel = {
        "PubMed": 0,
        "Europe PMC": 0,
        "Both": 0,
        "CT.gov raw": store.conn.execute("SELECT count(*) FROM source_trials").fetchone()[0],
        "CT.gov kept": len(trials),
    }
    for sources, n in rows:
        src = json.loads(sources)
        funnel["PubMed"] += n * ("pubmed" in src)
        funnel["Europe PMC"] += n * ("europepmc" in src)
        funnel["Both"] += n * ("pubmed" in src and "europepmc" in src)
    history = [
        {k: r[k] for k in ("source", "started_at", "finished_at", "status", "n_items")}
        for r in store.recent_runs(6)
    ]
    updated = store.conn.execute("SELECT max(finished_at) FROM ingest_runs WHERE status='ok'").fetchone()[0]
    p = config.profile() if private else {}
    return dict(
        grades=grades,
        top=[r for r in top if private or r["id"] in ids],
        trials=[
            compact_trial(t, tags.get(t.nct_id, []))
            if private
            else public_trial(t, store.tags_for("trial", t.nct_id))
            for t in selected
        ],
        stats=store.stats(),
        years=[
            list(r)
            for r in store.conn.execute(
                "SELECT year,category,count(*) FROM articles WHERE year IS NOT NULL GROUP BY year,category ORDER BY year"
            )
        ],
        evidence=dict(store.conn.execute("SELECT evidence,count(*) FROM articles GROUP BY evidence")),
        funnel=funnel,
        updated=updated,
        history=history,
        private=private,
        watched=(
            [r[0] for r in store.conn.execute("SELECT nct FROM watchlist")]
            if private
            and store.conn.execute("SELECT name FROM sqlite_master WHERE name='watchlist'").fetchone()
            else []
        ),
        defaults={
            k: p[k]
            for k in ("home_city", "max_distance", "distance_unit", "age", "sex")
            if config.known(p.get(k))
        },
    )


@lru_cache(maxsize=1)
def resources():
    fonts = ["/* " + p.read_text().replace("*/", "* /") + " */" for p in sorted(ASSETS.glob("*-OFL.txt"))]
    for family in ("Schibsted Grotesk", "IBM Plex Sans", "IBM Plex Mono"):
        name = family.lower().replace(" ", "")
        data = base64.b64encode((ASSETS / (name + ".woff2")).read_bytes()).decode()
        fonts.append(
            f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{data}) format('woff2')}}"
        )
    return (
        "".join(fonts) + (WEB / "static/navigator.css").read_text(),
        base64.b64encode((ASSETS / "places.tsv.gz").read_bytes()).decode(),
        json.loads((ASSETS / "countries.json").read_text()),
    )


def render(store, private=False):
    data = snapshot(store, private)
    css, places, countries = resources()
    template = (
        (WEB / "templates/navigator.html")
        .read_text()
        .replace("/*STYLES*/", css)
        .replace("/*SCRIPT*/", (WEB / "static/navigator.js").read_text())
    )
    while True:
        body = {k: v for k, v in data.items() if k not in ("trials", "grades")}
        body.update(places=places, countries=countries, records=packed(data["trials"]), grades=data["grades"])
        html = template.replace(
            "<!--SNAPSHOT-->",
            json.dumps(body, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"),
        )
        if private or len(html.encode()) <= BUDGET:
            return html
        if len(data["trials"]) < 2:
            raise ValueError("Static assets exceed the page budget")
        data["trials"] = data["trials"][: max(1, len(data["trials"]) * 3 // 4)]
        ids = {t["id"] for t in data["trials"]}
        data["top"] = [r for r in data["top"] if r["id"] in ids]


def export(store, path=None):
    dest = Path(path or config.EXPORT_PATH)
    dest.parent.mkdir(parents=True, exist_ok=True)
    html = render(store)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        tmp.write(html.encode())
    os.replace(tmp.name, dest)
    return dest
