"""Loopback Flask app. Personal defaults and inquiry drafts stay on the host."""

import re

from flask import Flask, abort, g, jsonify, redirect, render_template, request

from .. import analysis, config, grading
from .. import mechanisms as mech
from ..places import locate
from ..storage import Store


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB_PATH"] = str(db_path or config.DB_PATH)

    @app.template_filter("reader_text")
    def reader_text(value, source_label=None):
        if source_label and re.search(r"\bgrades?\b", value or "", re.I):
            return source_label
        return re.sub(r"\bgrade(s?)\b", r"level\1", value or "", flags=re.I)

    @app.before_request
    def check_origin():
        if (
            request.method == "POST"
            and request.headers.get("Origin")
            and request.headers["Origin"] != request.host_url.rstrip("/")
        ):
            abort(403)

    @app.after_request
    def private_response(response):
        response.headers["Cache-Control"] = "no-store"
        return response

    def store():
        if "store" not in g:
            g.store = Store(app.config["DB_PATH"])
        return g.store

    @app.teardown_appcontext
    def close(exc):
        if "store" in g:
            g.store.close()

    @app.context_processor
    def globals_():
        return dict(
            disclaimer=config.DISCLAIMER,
            updated=store().last_source_update() or "awaiting first ingest",
            MECH=mech.BY_ID,
            TAXONOMY=mech.TAXONOMY,
            FIT=mech.FIT_LABELS,
            EVID=mech.EVIDENCE_LABELS,
            CATEGORIES=mech.CATEGORY_LABELS,
        )

    @app.get("/")
    def index():
        from ..export import render

        return render(store(), private=True)

    @app.get("/fonts/<name>")
    def font(name):
        from flask import send_from_directory

        from ..places import ASSETS

        if name not in {"schibstedgrotesk.woff2", "ibmplexsans.woff2", "ibmplexmono.woff2"}:
            abort(404)
        return send_from_directory(ASSETS, name)

    @app.get("/mechanisms")
    def mechanisms_page():
        return redirect("/#research")

    @app.get("/mechanisms/<mid>")
    def mechanism_page(mid):
        if mid not in mech.BY_ID:
            abort(404)
        score = next(g for g in analysis.rank_mechanisms(store()) if g.mechanism.id == mid)
        recent, _ = store().search_articles(mechanism=mid, limit=10)
        matched, _ = store().search_articles(mechanism=mid, matching_profile=config.profile(), limit=5)
        trials = [
            store().get_trial(row[0])
            for row in store().conn.execute(
                "SELECT item_id FROM tags WHERE item_type='trial' AND mechanism_id=?", (mid,)
            )
        ]
        return render_template(
            "mechanism.html",
            m=mech.BY_ID[mid],
            research=score.summary(),
            counted_trials=set(score.trial_ids),
            recent=recent,
            matched=matched,
            trials=sorted(trials, key=lambda t: (not t.is_active, -t.max_phase, t.title)),
        )

    @app.get("/trials")
    def finder():
        return redirect("/?" + request.query_string.decode() + "#find")

    @app.get("/articles")
    def articles_page():
        a = request.args
        page = max(1, a.get("page", 1, type=int))
        items, total = store().search_articles(
            q=a.get("q"),
            mechanism=a.get("mechanism"),
            category=a.get("category"),
            matching_profile=config.profile() if a.get("match") == "1" else None,
            kind=a.get("kind"),
            outcome=a.get("outcome"),
            year_from=a.get("year_from", type=int),
            evidence=a.get("evidence"),
            preprints={"only": True, "exclude": False}.get(a.get("preprints")),
            limit=25,
            offset=25 * (page - 1),
        )
        tags = {x.uid: store().tags_for("article", x.uid) for x in items}
        mid = a.get("mechanism")
        dispositions = {
            x.uid: grading.paper_results(x.title, x.abstract, x.outcome, tags[x.uid], x.evidence)[mid]
            for x in items
            if mid in tags[x.uid]
        }
        return render_template(
            "articles.html",
            items=items,
            total=total,
            page=page,
            pages=(total + 24) // 25,
            tags=tags,
            dispositions=dispositions,
            args=a,
        )

    def detail(nct):
        t = store().get_trial(nct.upper())
        if t is None:
            import json

            from ..alerts import init
            from ..models import Trial

            init(store())
            row = (
                store()
                .conn.execute("SELECT data FROM watched_registry WHERE nct=?", (nct.upper(),))
                .fetchone()
            )
            if row is None:
                abort(404)
            t = Trial.from_dict(json.loads(row[0]))
        coords = locate(request.args.get("city") or config.profile().get("home_city")) or (
            request.args.get("lat", type=float),
            request.args.get("lon", type=float),
        )
        t.fit, t.fit_reasons = mech.trial_fit(t)
        info = analysis.enrollment_info(t, *coords)
        unit = request.args.get("unit") or config.profile().get("distance_unit")
        for site in info["sites"]:
            if "distance_km" in site:
                km = site["distance_km"]
                site["distance_label"] = f"{km:.1f} km" if unit == "km" else f"{km / 1.609344:.1f} mi"
        return t, info

    @app.get("/trials/<nct_id>")
    def trial_page(nct_id):
        t, info = detail(nct_id)
        return render_template("trial.html", t=t, info=info, tags=store().tags_for("trial", t.nct_id))

    @app.get("/api/trials/<nct_id>")
    def api_trial(nct_id):
        t, info = detail(nct_id)
        return jsonify(trial=t.to_dict(), enrollment=info, tags=store().tags_for("trial", t.nct_id))

    @app.get("/api/mechanisms")
    def api_mechanisms():
        rows = []
        for mechanism in analysis.rank_mechanisms(store()):
            row = mechanism.summary()
            row.update(
                trial_count=row["trials"],
                trials=mechanism.trial_ids,
                score=row["success"],
                active_trials=mechanism.active,
                max_phase=mechanism.phase,
            )
            rows.append(row)
        return jsonify(rows)

    @app.post("/watch/<nct_id>")
    def watch(nct_id):
        from ..alerts import watch_trial

        if not store().get_trial(nct_id):
            abort(404)
        watch_trial(store(), nct_id)
        if request.is_json:
            return jsonify(watched=True)
        return redirect("/trials/" + nct_id)

    @app.get("/setup")
    def setup():
        from ..alerts import setup_info

        return render_template("setup.html", **setup_info())

    @app.post("/setup/<action>")
    def setup_action(action):
        from .. import alerts

        if action == "start":
            alerts.ensure_topic()
        elif action == "test":
            alerts.test_delivery(store())
        elif action in ("pause", "resume"):
            alerts.init(store())
            alerts.set_value(store(), "paused", int(action == "pause"))
            store().commit()
        else:
            abort(404)
        return redirect("/setup")

    @app.get("/digest")
    def digest():
        from ..alerts import digest_text, init

        init(store())
        rows = store().conn.execute(
            "SELECT body,created FROM digest_items UNION ALL SELECT json_extract(details,'$.title') || ' · ' || kind || ' · https://clinicaltrials.gov/study/' || nct AS body,created FROM trial_events ORDER BY created DESC LIMIT 100 OFFSET ?",
            (100 * (max(1, request.args.get("page", 1, type=int)) - 1),),
        )
        return render_template(
            "digest.html", rows=[dict(created=r["created"], body=digest_text(r["body"])) for r in rows]
        )

    return app
