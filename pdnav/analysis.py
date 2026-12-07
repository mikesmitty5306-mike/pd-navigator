"""Mechanism ranking, trial filtering and enrollment helpers."""

from __future__ import annotations

import math
import re
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from . import config, grading
from . import mechanisms as mech
from .models import Trial
from .storage import Store


def parse_age_years(value: str | None) -> float | None:
    if not value:
        return None
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*(year|month|week|day)", value, re.I)
    if not m:
        return None
    n, unit = float(m.group(1)), m.group(2).lower()
    return n / {"year": 1, "month": 12, "week": 52, "day": 365}[unit]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, a)))


def _site_is_open(trial: Trial, loc: dict[str, Any]) -> bool:
    status = loc.get("status")
    return status in ("RECRUITING", "NOT_YET_RECRUITING", "ENROLLING_BY_INVITATION") or (
        not status and trial.is_open
    )


def sites(
    trial: Trial, lat: float | None = None, lon: float | None = None, open_only: bool = True
) -> list[dict]:
    out = []
    for loc in trial.locations:
        if open_only and not _site_is_open(trial, loc):
            continue
        site = dict(loc)
        if lat is not None and lon is not None and loc.get("lat") is not None and loc.get("lon") is not None:
            site["distance_km"] = haversine_km(lat, lon, loc["lat"], loc["lon"])
        out.append(site)
    out.sort(key=lambda s: (s.get("distance_km") is None, s.get("distance_km") or 0, s.get("country", "")))
    return out


def filter_trials(
    trials: list[Trial],
    *,
    status: str = "open",
    country: str | None = None,
    fit: str | None = None,
    age: float | None = None,
    sex: str | None = None,
    mechanism_ids: dict[str, list[str]] | None = None,
    mechanism: str | None = None,
    lat: float | None = None,
    lon: float | None = None,
    study_type=None,
    max_km=None,
) -> list[tuple[Trial, int | None]]:
    """Return (trial, nearest open site km) pairs matching the filters."""
    out = []
    for t in trials:
        if status == "recruiting" and t.status != "RECRUITING":
            continue
        if status == "closed" and t.status == "RECRUITING":
            continue
        if study_type and t.study_type != study_type:
            continue
        if status == "open" and not t.is_open:
            continue
        if status == "active" and not t.is_active:
            continue
        if fit and t.fit != fit:
            continue
        if mechanism and mechanism not in (mechanism_ids or {}).get(t.nct_id, []):
            continue
        if age is not None:
            lo, hi = parse_age_years(t.min_age), parse_age_years(t.max_age)
            if (lo is not None and age < lo) or (hi is not None and age > hi):
                continue
        if sex and t.sex and t.sex not in ("ALL", sex.upper()):
            continue
        open_sites = sites(t, lat, lon, open_only=status == "open")
        if status == "recruiting":
            open_sites = [s for s in open_sites if not s.get("status") or s["status"] == "RECRUITING"]
        if country:
            open_sites = [s for s in open_sites if (s.get("country") or "").casefold() == country.casefold()]
            if not open_sites:
                continue
        dists = [s["distance_km"] for s in open_sites if "distance_km" in s]
        if max_km is not None and (not dists or min(dists) > max_km):
            continue
        out.append((t, min(dists) if dists else None))
    out.sort(key=lambda p: (p[1] is None, p[1] or 0, -p[0].max_phase, p[0].nct_id))
    return out


def criteria_list(block: str) -> list[str]:
    items = []
    for line in block.splitlines():
        line = re.sub(r"^\s*(?:[*\-•]|\d+[.)])\s*", "", line).strip()
        if line and not re.fullmatch(r"(?:inclusion|exclusion) criteria\s*:?", line, re.I):
            items.append(line)
    return items


def enrollment_info(
    trial: Trial, lat: float | None = None, lon: float | None = None, profile=None
) -> dict[str, Any]:
    """Everything a person needs to contact a study team about joining."""
    inclusion, exclusion = mech.split_eligibility(trial.eligibility)
    open_sites = sites(trial, lat, lon, open_only=False)
    p = config.profile() if profile is None else profile

    def blank(key):
        return p[key] if config.known(p.get(key)) else ""

    contacts = [c for c in trial.central_contacts if c.get("email") or c.get("phone")]
    site_contacts = [c for s in open_sites for c in s.get("contacts", []) if c.get("email") or c.get("phone")]
    if not contacts:
        contacts = site_contacts
    email = next((c["email"] for c in [*contacts, *site_contacts] if c.get("email")), "")
    subject = f"Inquiry about participating in {trial.nct_id}"
    body = (
        f"Hello,\n\nI am interested in learning whether I may be eligible for the study "
        f'"{trial.title}" ({trial.nct_id}, {trial.url}).\n\n'
        "About me:\n- Diagnosis: Parkinson’s disease\n"
        f"- Diagnosis year: {blank('diagnosis_year')}\n- Age: {blank('age')}\n- City: {blank('home_city')}\n"
        f"- Treating neurologist: {blank('treating_neurologist')}\n\n"
        "Could you tell me about next steps for screening?\n\nThank you,\n"
    )
    recipient = urllib.parse.quote(email, safe="@+.-_")
    mailto = f"mailto:{recipient}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"
    return {
        "registry_url": trial.url,
        "accepting": trial.is_open,
        "status": trial.status_label,
        "fit": mech.FIT_LABELS.get(trial.fit, trial.fit),
        "contacts": contacts,
        "sites": open_sites,
        "mailto": mailto,
        "age_range": f"{trial.min_age or 'no minimum'} – {trial.max_age or 'no maximum'}",
        "sex": (trial.sex or "ALL").title(),
        "inclusion": criteria_list(inclusion),
        "exclusion": criteria_list(exclusion),
    }


EARLY_RESEARCH = "Early research"
EARLY_HUMAN = "Early human testing"
TESTING_IN_PEOPLE = "Being tested in people"
ENCOURAGING = "Encouraging human results"
STAGE_GRADES = {ENCOURAGING: "A", TESTING_IN_PEOPLE: "B", EARLY_HUMAN: "C", EARLY_RESEARCH: "D"}
STAGE_ACTIVE_STATUSES = {"RECRUITING", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING"}


@dataclass
class MechanismScore:
    mechanism: mech.Mechanism
    clinical: Counter = field(default_factory=Counter)
    lab: Counter = field(default_factory=Counter)
    paper_dispositions: dict = field(default_factory=dict)
    trial_ids: list = field(default_factory=list)
    active: int = 0
    phase: float = 0
    stopped: list = field(default_factory=list)
    recent: int = 0
    prior: int = 0
    active_phase1: int = 0
    active_phase2_3: int = 0

    @staticmethod
    def support(counts):
        n = sum(counts[k] for k in grading.DIRECTIONS)
        support = (counts["positive"] + 0.5 * counts["mixed"] + 1) / (n + 2)
        confidence = min(n / 10, 1)
        return 40 + confidence * (100 * support - 40)

    @staticmethod
    def support_line(counts, kind, score):
        n = sum(counts[k] for k in grading.DIRECTIONS)
        results = "result" if n == 1 else "results"
        why = (
            "no results counted"
            if not n
            else "few results, so pulled toward neutral"
            if n < 10
            else "full weight"
        )
        return (
            f"{counts['positive']} positive, {counts['negative']} negative, "
            f"{counts['mixed']} mixed {kind} {results} → {score:g} (40 is neutral, {why})."
        )

    def research_stage(self, score):
        if self.mechanism.kind == "biomarker":
            return None, None
        if score >= 65:
            return ENCOURAGING, "the evidence score reached the 65-point threshold."
        if self.active_phase2_3:
            n = self.active_phase2_3
            return TESTING_IN_PEOPLE, f"{n} active phase 2–3 {'trial' if n == 1 else 'trials'}."
        if score >= 55:
            return TESTING_IN_PEOPLE, "the evidence score reached the 55-point threshold."
        if self.active_phase1:
            n = self.active_phase1
            return EARLY_HUMAN, f"{n} active phase 1 {'trial' if n == 1 else 'trials'}."
        if score >= 45:
            return EARLY_HUMAN, "the evidence score reached the 45-point threshold."
        return EARLY_RESEARCH, "the evidence score is below 45."

    def summary(self):
        c, p = self.support(self.clinical), self.support(self.lab)
        stops = len(self.stopped)
        t = max(0, min(100, 20 * self.phase + 5 * min(self.active, 4) - 12 * stops))
        score = round(0.5 * c + 0.25 * p + 0.25 * t, 2)
        n = sum(self.clinical.values()) + sum(self.lab.values())
        limited = sum(self.clinical[k] for k in grading.DIRECTIONS) < 3
        stage, reason = self.research_stage(score)
        total = len(self.trial_ids)
        furthest = (
            "Early phase 1"
            if self.phase == 0.5
            else f"Phase {self.phase:g}"
            if self.phase
            else "No numbered phase reported"
        )
        momentum = round(self.recent / self.prior, 2) if self.prior else None
        if momentum is None:
            momentum_text = "No papers in the earlier three years to compare with."
        else:
            change = round(100 * (momentum - 1))
            trend = (
                f"{abs(change)}% {'more' if change > 0 else 'fewer'} papers"
                if change
                else "About the same number of papers"
            )
            momentum_text = f"{trend} in the latest three calendar years compared with the three before."
        phase = f"highest phase {self.phase:g}" if self.phase else "no numbered phase"
        trial_line = (
            f"{total} matching interventional {'trial' if total == 1 else 'trials'}, "
            f"{phase} (×20), {self.active} active (5 each, up to 4), "
            f"{stops} safety or futility {'stop' if stops == 1 else 'stops'} (−12 each) "
            f"→ {t:g} on a 0–100 scale."
        )
        return dict(
            id=self.mechanism.id,
            name=self.mechanism.name,
            kind=self.mechanism.kind,
            description=self.mechanism.description,
            clinSupport=round(c, 2),
            preSupport=round(p, 2),
            trialRecord=dict(score=t, phase=self.phase, active=self.active, stopped=self.stopped),
            success=score,
            grade=STAGE_GRADES[stage] if stage else None,
            stage=stage,
            stageReason=reason,
            limited=limited and stage is not None,
            clinicalExplanation=self.support_line(self.clinical, "human", round(c, 2)),
            labExplanation=self.support_line(self.lab, "lab", round(p, 2)),
            trialExplanation=trial_line,
            articles=n,
            clinical=dict(self.clinical),
            lab=dict(self.lab),
            momentum=momentum,
            momentumText=momentum_text,
            furthestPhase=furthest,
            trials=len(self.trial_ids),
        )


def adverse_stop(reason):
    """Only penalize an affirmative futility/efficacy or safety stop."""
    for clause in re.split(r"[.;\n]|\bhowever\b", reason or "", flags=re.I):
        if re.search(
            r"(?:not|unrelated|without|no)\b.{0,55}?(?:safety|efficacy|toxicity|adverse|futil)", clause, re.I
        ):
            continue
        if re.search(
            r"futil|lack of efficacy|insufficient efficacy|unlikely to demonstrate efficacy", clause, re.I
        ):
            return "futility"
        if re.search(
            r"toxicity|adverse (?:event|reaction)|safety (?:concern|reason|issue|signal|information)|due to safety",
            clause,
            re.I,
        ):
            return "safety"
    return None


def rank_mechanisms(store: Store, today=None, kinds=None):
    scores = {m.id: MechanismScore(m) for m in mech.TAXONOMY}
    y = (today or date.today()).year
    rows = store.conn.execute(
        """SELECT mechanism_id,kind,outcome,count(*) n,
        sum(year BETWEEN ? AND ?) recent,sum(year BETWEEN ? AND ?) prior
        FROM tags JOIN articles INDEXED BY idx_outcome_facts ON uid=item_id WHERE item_type='article' GROUP BY mechanism_id,kind,outcome""",
        (y - 2, y, y - 5, y - 3),
    )
    for mid, kind, outcome, n, recent, prior in rows:
        s = scores[mid]
        if outcome not in grading.DIRECTIONS:
            getattr(s, kind)[outcome] += n
        s.recent += recent or 0
        s.prior += prior or 0
    # Older records can contain a symptom finding even if their general outcome
    # was unclear. Evaluate all topic tags together to distinguish the study arms.
    rows = store.conn.execute("""
        SELECT title, abstract, outcome, kind, uid, group_concat(mechanism_id), evidence
        FROM tags JOIN articles INDEXED BY idx_outcome_facts ON uid=item_id WHERE item_type='article'
        AND (outcome IN ('positive','negative','mixed') OR (
            evidence IN ('clinical','animal','in_vitro') AND uid IN
            (SELECT item_id FROM tags WHERE item_type='article' AND mechanism_id='symptomatic')))
        GROUP BY uid
    """)
    for title, abstract, outcome, kind, uid, topics, evidence in rows:
        for mid, disposition in grading.paper_results(
            title, abstract, outcome, topics.split(","), evidence
        ).items():
            s = scores[mid]
            counts = getattr(s, kind)
            if outcome not in grading.DIRECTIONS:
                if disposition == outcome:
                    continue
                counts[outcome] -= 1
                if not counts[outcome]:
                    del counts[outcome]
            counts[disposition] += 1
            s.paper_dispositions[uid] = disposition
    tags = store.all_tags("trial")
    disease_mechanisms = [m.id for m in mech.TAXONOMY if m.kind == "mechanism"]
    for t in store.iter_trials():
        if t.status in STAGE_ACTIVE_STATUSES and t.max_phase in (1, 2, 3):
            for mid in grading.intervention_mechanisms(t, disease_mechanisms):
                if t.max_phase == 1:
                    scores[mid].active_phase1 += 1
                else:
                    scores[mid].active_phase2_3 += 1
        for mid in grading.trial_mechanisms(t, tags.get(t.nct_id, [])):
            s = scores[mid]
            s.trial_ids.append(t.nct_id)
            s.phase = max(s.phase, t.max_phase)
            s.active += int(t.is_active)
            if t.status in ("SUSPENDED", "WITHDRAWN", "TERMINATED") and adverse_stop(t.why_stopped):
                s.stopped.append(dict(id=t.nct_id, reason=t.why_stopped))
    return sorted(
        (s for s in scores.values() if not kinds or s.mechanism.kind in kinds),
        key=lambda s: (s.mechanism.kind != "biomarker", s.summary()["success"]),
        reverse=True,
    )


def rank_trials(trials, tags, research, open_to_me=True, *, include_fit=True):
    lookup = {g["id"]: g for g in research}
    result = []
    for t in trials:
        if (
            t.status != "RECRUITING"
            or t.study_type != "INTERVENTIONAL"
            or t.design.get("primaryPurpose") != "TREATMENT"
        ):
            continue
        if open_to_me and t.fit == "likely_excluded":
            continue
        mids = tags.get(t.nct_id, [])
        values = [lookup[m]["success"] for m in mids if m in lookup and lookup[m]["stage"] is not None]
        design = (
            int(t.design.get("allocation") == "RANDOMIZED")
            + int(
                t.design.get("maskingInfo", {}).get("masking") in ("SINGLE", "DOUBLE", "TRIPLE", "QUADRUPLE")
            )
            + min(1, (t.enrollment or 0) / 100)
        ) / 3
        target = (
            1
            if re.search(
                r"disease.modif|slow.{0,12}progression|neuroprotect", t.title + " " + t.summary, re.I
            )
            else 0.5
            if "symptomatic" in mids
            else 0.25
        )
        parts = dict(
            mechanism=round(0.35 * max(values, default=0), 2),
            phase=round(25 * min(1, t.max_phase / 3), 2),
            design=round(15 * design, 2),
            target=round(15 * target, 2),
        )
        row = dict(id=t.nct_id, title=t.title, parts=parts)
        if include_fit:
            row["fit"] = t.fit
            parts["fit"] = {"likely_eligible": 10, "check_with_team": 5, "likely_excluded": 0}[t.fit]
        row["score"] = round(sum(parts.values()), 2)
        result.append(row)
    return sorted(result, key=lambda r: (-r["score"], r["id"]))
