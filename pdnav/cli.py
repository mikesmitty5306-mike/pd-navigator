"""Command-line entry points for the private navigator."""

import argparse
import json
import os
from datetime import date

from . import analysis, config, pipeline
from .places import locate
from .storage import Store


def main(argv=None):
    p = argparse.ArgumentParser(prog="pdnav")
    p.add_argument("--db", default=str(config.DB_PATH))
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("ingest")
    s.add_argument("--sources", nargs="+", choices=pipeline.ALL_SOURCES, default=pipeline.ALL_SOURCES)
    s.add_argument("--since", type=date.fromisoformat)
    s.add_argument("--max", type=int)
    s = sub.add_parser("mechanisms")
    s.add_argument("--top", type=int, default=20)
    s.add_argument("--all", action="store_true")
    for name in ("retag", "stats", "report", "export", "refresh"):
        sub.add_parser(name)
    for name in ("trials", "trial"):
        s = sub.add_parser(name)
        s.add_argument("--lat", type=float)
        s.add_argument("--lon", type=float)
        if name == "trial":
            s.add_argument("nct_id")
        else:
            s.add_argument(
                "--status", choices=["open", "active", "all", "recruiting", "closed"], default="open"
            )
            for key in ("country", "sex", "mechanism", "fit", "study-type", "city"):
                s.add_argument("--" + key)
            s.add_argument("--age", type=float)
            s.add_argument("--distance", type=float)
            s.add_argument("--unit", choices=["mi", "km"], default="mi")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=5000)
    s = sub.add_parser("watch")
    s.add_argument("nct_id")
    for name, choices in (
        ("notify", ["setup", "test", "pause", "resume", "log"]),
        ("schedule", ["install", "status", "remove"]),
    ):
        sub.add_parser(name).add_argument("action", choices=choices)
    a = p.parse_args(argv)
    if a.command == "serve":
        from .web.app import create_app

        create_app(a.db).run(host=a.host, port=a.port)
        return
    store = Store(a.db, public=os.getenv("PDNAV_PUBLIC_RUN") == "1")
    try:
        run(a, store)
        if a.command in ("mechanisms", "trials", "trial", "report"):
            print(config.DISCLAIMER)
    finally:
        store.close()


def run(a, store):
    cmd = a.command
    if cmd == "ingest":
        print(pipeline.ingest(store, a.sources, since=a.since, max_results=a.max))
    elif cmd == "stats":
        print(store.stats())
        for r in store.recent_runs():
            print(dict(r))
    elif cmd == "retag":
        print(pipeline.retag(store))
    elif cmd == "mechanisms":
        for g in analysis.rank_mechanisms(store, kinds=None if a.all else ("mechanism",))[: a.top]:
            s = g.summary()
            print(s["stage"] or "Detection research", s["success"], s["name"], "limited" if s["limited"] else "")
    elif cmd == "trial":
        t = store.get_trial(a.nct_id.upper())
        if t:
            print(t.title, json.dumps(analysis.enrollment_info(t, a.lat, a.lon), indent=2))
        else:
            print("Trial not found.")
    elif cmd in ("trials", "report"):
        if cmd == "report":
            p = config.profile()
            coord = locate(p.get("home_city"))
            if not coord or not config.known(p.get("max_distance")):
                print("Set home_city and max_distance in profile.toml to calculate nearby trials.")
                return
            filters = dict(
                fit="likely_eligible",
                status="recruiting",
                lat=coord[0],
                lon=coord[1],
                max_km=p["max_distance"] * (1 if p.get("distance_unit") == "km" else 1.609344),
            )
        else:
            coord = locate(a.city) or (a.lat, a.lon)
            filters = dict(
                status=a.status,
                age=a.age,
                sex=a.sex,
                fit=a.fit,
                country=a.country,
                lat=coord[0],
                lon=coord[1],
                study_type=a.study_type,
                mechanism=a.mechanism,
                mechanism_ids=store.all_tags("trial"),
                max_km=None if a.distance is None else a.distance * (1 if a.unit == "km" else 1.609344),
            )
        trials = list(store.iter_trials())
        if cmd == "report":
            from .mechanisms import trial_fit

            for t in trials:
                t.fit, t.fit_reasons = trial_fit(t, p)
        for t, km in analysis.filter_trials(trials, **filters):
            print(t.nct_id, t.status_label, t.fit, f"{km:.1f} km" if km is not None else "", t.title)
    elif cmd == "export":
        from .export import export

        print(export(store))
    elif cmd == "refresh":
        from .refresh import refresh

        if store.public:
            from .hosted import refresh_public

            refresh_public(store)
        else:
            refresh(store)
    elif cmd in ("watch", "notify"):
        from .alerts import command

        command(store, a)
    elif cmd == "schedule":
        from .schedule import schedule

        schedule(store, a.action)
