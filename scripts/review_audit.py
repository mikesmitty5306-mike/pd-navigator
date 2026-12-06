"""Re-score the frozen reviewed sample. Reads local data only."""

import csv
from datetime import date
from pathlib import Path

from pdnav import config, mechanisms
from pdnav.storage import Store


def main():
    store = Store(config.DB_PATH)
    synthetic = dict(
        age=62,
        sex="FEMALE",
        diagnosis_year=2021,
        onset_age=55,
        hoehn_yahr=2,
        on_levodopa=True,
        motor_fluctuations=True,
        dbs=False,
        genetics=["none found"],
    )
    totals = {}
    with (Path(__file__).with_name("audit.csv")).open() as f:
        for row in csv.DictReader(f):
            if row["id"].startswith("NCT"):
                kind = "fit"
                t = store.get_trial(row["id"])
                if not t:
                    continue
                result, _ = mechanisms.trial_fit(t, synthetic, date(2026, 12, 6))
            else:
                kind = "outcome"
                a = store.get_article(row["id"])
                if not a:
                    continue
                mechanisms.classify_article(a)
                result = a.outcome
            counter = totals.setdefault(kind, [0, 0, 0])
            counter[0] += 1
            counter[1] += row["before"] != row["reviewed"]
            counter[2] += result != row["reviewed"]
            if result != row["reviewed"]:
                print(row["id"], "reviewed", row["reviewed"], "rule", result)
    for kind, (n, b, a) in totals.items():
        print(f"{kind}: {b}/{n} ({b / n:.1%}) before, {a}/{n} ({a / n:.1%}) after")


if __name__ == "__main__":
    main()
