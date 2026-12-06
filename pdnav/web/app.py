"""Loopback Flask app. Personal defaults and inquiry drafts stay on the host."""
from flask import Flask, abort, g, jsonify, redirect, render_template, request

from .. import analysis, config, mechanisms as mech
from ..places import locate
from ..storage import Store


def create_app(db_path=None):
    app=Flask(__name__)
    app.config["DB_PATH"]=str(db_path or config.DB_PATH)

    def store():
        if "store" not in g:
            g.store=Store(app.config["DB_PATH"])
        return g.store

    @app.teardown_appcontext
    def close(exc):
        if "store" in g: g.store.close()

    @app.context_processor
    def globals_():
        row=store().conn.execute("SELECT max(finished_at) FROM ingest_runs WHERE status='ok'").fetchone()
        return dict(disclaimer=config.DISCLAIMER,updated=row[0] or "awaiting first ingest",MECH=mech.BY_ID,
                    TAXONOMY=mech.TAXONOMY,FIT=mech.FIT_LABELS,EVID=mech.EVIDENCE_LABELS,CATEGORIES=mech.CATEGORY_LABELS)

    @app.get("/")
    def index():
        from ..export import render
        return render(store(),private=True)

    @app.get("/mechanisms")
    def mechanisms_page():
        return redirect("/#grades")

    @app.get("/mechanisms/<mid>")
    def mechanism_page(mid):
        if mid not in mech.BY_ID: abort(404)
        return redirect("/articles?mechanism="+mid)

    @app.get("/trials")
    def finder():
        return redirect("/?"+request.query_string.decode()+"#find")

    @app.get("/articles")
    def articles_page():
        a=request.args
        page=max(1,a.get("page",1,type=int))
        items,total=store().search_articles(q=a.get("q"),mechanism=a.get("mechanism"),category=a.get("category"),
            kind=a.get("kind"),outcome=a.get("outcome"),year_from=a.get("year_from",type=int),
            evidence=a.get("evidence"),preprints={"only":True,"exclude":False}.get(a.get("preprints")),
            limit=25,offset=25*(page-1))
        return render_template("articles.html",items=items,total=total,page=page,pages=(total+24)//25,
            tags={x.uid:store().tags_for("article",x.uid) for x in items},args=a)

    def detail(nct):
        t=store().get_trial(nct.upper()) or abort(404)
        coords=locate(request.args.get("city") or config.profile().get("home_city")) or (
            request.args.get("lat",type=float),request.args.get("lon",type=float))
        t.fit,t.fit_reasons=mech.trial_fit(t)
        return t,analysis.enrollment_info(t,*coords)

    @app.get("/trials/<nct_id>")
    def trial_page(nct_id):
        t,info=detail(nct_id)
        return render_template("trial.html",t=t,info=info,tags=store().tags_for("trial",t.nct_id))

    @app.get("/api/trials/<nct_id>")
    def api_trial(nct_id):
        t,info=detail(nct_id)
        return jsonify(trial=t.to_dict(),enrollment=info,tags=store().tags_for("trial",t.nct_id))

    @app.get("/api/mechanisms")
    def api_mechanisms():
        return jsonify([s.summary() for s in analysis.rank_mechanisms(store())])

    @app.post("/watch/<nct_id>")
    def watch(nct_id):
        from ..alerts import watch_trial
        if not store().get_trial(nct_id): abort(404)
        watch_trial(store(),nct_id)
        if request.is_json: return jsonify(watched=True)
        return redirect("/trials/"+nct_id)

    @app.get("/setup")
    def setup():
        from ..alerts import setup_page
        return setup_page()

    return app
