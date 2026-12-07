"""Editable PD taxonomy and evidence rules. Matches are retained for audit."""

import re
from dataclasses import dataclass
from datetime import date

from . import config
from .screen import split_eligibility


@dataclass(frozen=True)
class Mechanism:
    id: str
    name: str
    kind: str
    description: str
    patterns: tuple
    agents: tuple


def mechanism(mid, name, description, pattern, agents="", kind="mechanism"):
    return Mechanism(mid, name, kind, description, (pattern,), tuple(filter(None, agents.split("|"))))


TAXONOMY = (
    mechanism(
        "asyn_aggregation",
        "α-Synuclein aggregation & spread",
        "Researchers are studying ways to stop a protein called alpha-synuclein from clumping together and spreading between cells.",
        r"(?:α|alpha)[ -]?synuclein.{0,35}?(?:aggregat\w*|spread|fibril\w*|misfold\w*|propagat\w*)",
        "minzasolmin|UCB0599|anle138b|buntanetap|posiphen|ANVS401",
    ),
    mechanism(
        "asyn_immunity",
        "α-Synuclein immunotherapy",
        "These studies use antibodies or vaccines to help the immune system recognise a protein called alpha-synuclein.",
        r"(?:α|alpha)[ -]?synuclein.{0,30}?(?:immunotherap\w*|vaccin\w*|antibod\w*)",
        "prasinezumab|PRX002|RO7046015|cinpanemab|BIIB054|UB-312|ACI-7104",
    ),
    mechanism(
        "lrrk2",
        "LRRK2 kinase / LRRK2 lowering",
        "Researchers are testing whether reducing the amount or activity of a protein called LRRK2 can help people with Parkinson’s.",
        r"\bLRRK2\b|leucine.rich repeat kinase 2",
        "BIIB122|DNL151|BIIB094|ION859",
    ),
    mechanism(
        "lysosome",
        "GBA1 / lysosome / autophagy",
        "These studies look at ways to help cells break down and clear waste.",
        r"\bGBA1?\b|lysosom\w*|autophag\w*|glucocerebrosidase",
        "ambroxol|venglustat|BIA 28-6156",
    ),
    mechanism(
        "mitochondria",
        "Mitochondria & PINK1–Parkin",
        "These studies look at how cells care for and replace the tiny structures that supply their energy.",
        r"mitochondri\w*|mitophag\w*|\b(?:PINK1|Parkin|PRKN)\b",
    ),
    mechanism(
        "oxidative",
        "Oxidative stress & iron",
        "These studies explore whether changing how cells handle iron can protect them from damage.",
        r"oxidative stress|iron chelat\w*|iron overload|ferroptosis",
        "deferiprone",
    ),
    mechanism(
        "neuroinflammation",
        "Neuroinflammation & immune modulation",
        "Researchers are exploring how inflammation in the brain affects the cells involved in Parkinson’s.",
        r"neuroinflamm\w*|microglial? activation|immunomodulat\w*",
    ),
    mechanism(
        "glp1",
        "GLP-1 / insulin signalling",
        "These studies explore how hormones that help the body manage blood sugar might affect brain cells.",
        r"GLP[- ]?1\b|glucagon.like peptide|insulin signal\w*",
        "exenatide|lixisenatide|NLY01",
    ),
    mechanism(
        "calcium",
        "Calcium channels & urate",
        "These studies test ways to change how calcium enters cells or how the body handles a substance called urate.",
        r"calcium channel\w*|\burate\b",
        "isradipine|inosine",
    ),
    mechanism(
        "cabl",
        "c-Abl kinase inhibition",
        "These studies test whether blocking a protein called c-Abl can help protect brain cells.",
        r"\bc[- ]abl\b",
        "nilotinib|risvodetinib|IkT-148009",
    ),
    mechanism(
        "gene_therapy",
        "Neurotrophic & gene therapy",
        "Researchers are testing ways to deliver genes or growth signals to support brain cells.",
        r"neurotroph\w*|gene therap\w*|\bGDNF\b",
        "AB-1005|AAV2-GDNF",
    ),
    mechanism(
        "cell",
        "Cell replacement",
        "Researchers are testing whether transplanted cells can replace cells that make dopamine, a chemical that helps control movement.",
        r"cell replacement|cell transplant\w*|dopaminergic progenitor\w*",
        "bemdaneprocel",
    ),
    mechanism(
        "gut",
        "Gut–brain axis & microbiome",
        "These studies explore how microbes in the gut interact with the brain.",
        r"gut[– -]brain|microbiom\w*|microbiota",
    ),
    mechanism(
        "genetics",
        "Genetics",
        "Researchers are studying how inherited differences in genes affect Parkinson’s.",
        r"\b(?:LRRK2|GBA1?|PRKN|SNCA|PINK1|PARK7|VPS35)\b|genetic\w*",
    ),
    mechanism(
        "biomarkers",
        "Biomarkers & early diagnosis",
        "These studies look for signs that can help detect Parkinson’s or track changes over time.",
        r"biomarker\w*|seed amplification assay|DaTscan|\bNfL\b|neurofilament light|skin biops\w*",
        kind="biomarker",
    ),
    mechanism(
        "symptomatic",
        "Research on symptom relief",
        "These studies test medicines, devices and rehabilitation. The score counts findings about symptoms, such as changes in walking or tremor.",
        r"\blevodopa\b|dopamine agonist\w*|MAO[- ]?B|COMT inhibitor\w*|\bDBS\b|deep brain stimulation|focused ultrasound|exercise|physiotherap\w*",
        "ABBV-951|foslevodopa|foscarbidopa|ND0612|apomorphine|istradefylline|KW-6002|tavapadon|PF-06649751|CVL-751",
        kind="symptomatic",
    ),
)
BY_ID = {m.id: m for m in TAXONOMY}


def agent_pattern(name):
    return r"\b" + re.sub(r"[ -]+", "[- ]?", re.escape(name).replace(r"\-", "-").replace(r"\ ", " ")) + r"\b"


_PATTERNS = {
    m.id: re.compile("|".join([*m.patterns, *(agent_pattern(a) for a in m.agents)]), re.I) for m in TAXONOMY
}


def tag_text(text):
    matches = {}
    for mid, pattern in _PATTERNS.items():
        hits = list(dict.fromkeys(m.group() for m in pattern.finditer(text)))
        if hits:
            matches[mid] = hits[:8]
    return matches


GENES = r"\b(?:LRRK2|GBA1?|PRKN|PARK2|SNCA|PINK1|PARK7|VPS35)\b"
CATEGORY_LABELS = {
    "genetic_pd": "Genetic PD",
    "early_onset": "Early onset",
    "prodromal": "Prodromal",
    "general_pd": "General PD",
}
FIT_LABELS = {
    "likely_eligible": "Likely eligible",
    "check_with_team": "Check with the study team",
    "likely_excluded": "Likely excluded",
}


def category_match(text):
    for category, pattern in (
        ("genetic_pd", GENES),
        ("early_onset", r"(young|early)[ -]onset|\bYOPD\b"),
        ("prodromal", r"prodromal|\bRBD\b|hyposmia|at.risk|REM sleep behavio[u]?r disorder"),
    ):
        hit = re.search(pattern, text, re.I)
        if hit:
            return category, hit.group()
    return "general_pd", ""


def article_category(text):
    return category_match(text)[0]


def genes_in(text):
    aliases = {"GBA": "GBA1", "PARK2": "PRKN"}
    return {aliases.get(g, g) for g in re.findall(GENES, text.upper())}


def matches_profile(article, profile):
    if article.category == "general_pd":
        return True
    if article.category == "early_onset":
        return config.known(profile.get("onset_age")) and float(profile["onset_age"]) < 50
    if article.category == "genetic_pd":
        return bool(genes_in(article.text) & genes_in(" ".join(profile.get("genetics", []))))
    return False


EVIDENCE_LABELS = {
    "clinical": "Clinical trial",
    "human_observational": "Human observational",
    "postmortem": "Human neuropathology",
    "animal": "Animal model",
    "in_vitro": "Cell / in vitro",
    "review": "Review",
    "other": "Other",
}
RULES = [
    ("review", r"systematic review|meta.analysis|\breview\b"),
    ("animal", r"\bmice\b|\bmouse\b|\brats?\b|animal model|drosophila|zebrafish|macaque"),
    ("in_vitro", r"cell line|in vitro|cultured|\biPSCs?\b|induced pluripotent|organoid"),
    ("postmortem", r"post[- ]?mortem|autops\w+|brain bank"),
    (
        "clinical",
        r"randomi[sz]ed|placebo[- ]controlled|clinical trial|\bphase (?:[1234]|I{1,3}|IV)\b|open[- ]label",
    ),
    ("human_observational", r"\bpatients?\b|cohort|participants|case reports?|case series|registry"),
]


def evidence(text, pub_types):
    for block in (" ".join(pub_types), text):
        for label, pattern in RULES:
            hit = re.search(pattern, block, re.I)
            if hit:
                return label, hit.group()
    return "other", ""


def classify_evidence(text, pub_types):
    return evidence(text, pub_types)[0]


OUTCOMES = {
    "negative": r"did not (?:significantly )?(?:improve|meet|reduce|slow|differ)|no (?:statistically )?significant (?:benefit|difference|improvement|effect)|failed to meet|no benefit|no improvement",
    "positive": r"significantly (?:improved|reduced|increased survival|slowed|reversed the deficit)|(?:blocked|prevented|can block) (?:\w+ ){0,3}neurodegeneration|restored (?:basal ganglia|motor) function|improved (?:PD-associated )?gait disorders|improved (?:motor|survival)|reduced (?:motor deficits|neuronal loss)|met (?:its |the )?primary (?:end\s?point|outcome)",
    "safety": r"well[- ]tolerated|generally safe|acceptable safety|safety concerns?|dose.limiting toxicity",
}


def classify_article(a):
    a.category, a.category_text = category_match(a.text)
    a.evidence, a.evidence_text = evidence(a.title + " " + a.abstract, a.pub_types)
    a.kind = "lab" if a.evidence in ("animal", "in_vitro", "postmortem") else "clinical"
    a.outcome, a.outcome_text = "unclear", ""
    if a.evidence not in ("clinical", "animal", "in_vitro") or re.search(r"\bprotocol\b", a.title, re.I):
        return
    hits = {}
    for sentence in re.split(r"(?<=[.!?])\s+|\n", a.abstract or a.title):
        for label, pattern in OUTCOMES.items():
            if re.search(pattern, sentence, re.I):
                hits.setdefault(label, sentence.strip())
    if hits:
        a.outcome = (
            "mixed" if "positive" in hits and "negative" in hits else next(k for k in OUTCOMES if k in hits)
        )
        a.outcome_text = " ".join(dict.fromkeys(hits.values()))


def age_years(value):
    m = re.match(r"(\d+(?:\.\d+)?)\s*(year|month|week|day)", value or "", re.I)
    return float(m[1]) / {"year": 1, "month": 12, "week": 52, "day": 365}[m[2].lower()] if m else None


def stage_requirement(text):
    """Parse the stage adjacent to H&Y, ignoring ages, numbering and citations."""
    text = text.replace("\\", "")
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}
    text = re.sub(r"\b(?:IV|III|II|I|V)\b", lambda m: str(roman[m[0]]), text)
    stage = r"([0-5](?:\.5|\.0)?)"
    ranges = re.search(
        r"(?:stage[s]?\s*)?" + stage + r"\s*(?:[-–&]|or|to|through|and)\s*" + stage + r"\b", text, re.I
    )
    if ranges:
        return float(ranges[1]), float(ranges[2]), True, True
    # Stage may be preceded by an eligibility-list number, which is irrelevant.
    marker = re.search(r"Hoehn|H\s*&\s*Y|\bHYS\b", text, re.I)
    if not marker:
        return None
    tail = text[marker.start() :]
    hit = re.search(r"(?<![\d.])" + stage + r"(?![\d.])", tail)
    if not hit:
        return None
    n = float(hit[1])
    if re.search(r"≤|<=|less than or equal|or less|or lower|up to|at most", tail, re.I):
        return 0, n, True, True
    if re.search(r"≥|>=|greater than or equal|or higher|or above|at least", tail, re.I):
        return n, 5, True, True
    if re.search(r"<|less than|below", tail, re.I):
        return 0, n, True, False
    if re.search(r">|greater than|above", tail, re.I):
        return n, 5, False, True
    return n, n, True, True


def _assess_criterion(text, excluded, p, today, reasons, check):
    def flag(field, required):
        check(field, text, lambda value: value == (required != excluded))

    if re.search(r"\bDBS\b|deep brain stimulation|neurosurgery|focused ultrasound", text, re.I):
        if excluded or re.search(r"prior|history|previous|without|no ", text, re.I):
            flag("dbs", not bool(re.search(r"without|no (?:prior|previous)", text, re.I)))
    if re.search(r"de novo|untreated|drug.na.ve|not (?:taking|on) levodopa|levodopa.na.ve", text, re.I):
        # False means only that levodopa is not being taken now.
        if p.get("on_levodopa") is False and not re.search(r"not (?:taking|on) levodopa", text, re.I):
            reasons.append(dict(field="treatment history", criterion=text, decision="check_with_team"))
        else:
            check("on_levodopa", text, lambda v: bool(v) == excluded)
    elif re.search(
        r"(?:on|taking|receiving|treated with|stable dose of) (?:oral )?(?:levodopa|L[- ]dopa)", text, re.I
    ):
        flag("on_levodopa", True)
    optional = re.search(
        r"with or without|regardless of|presence or absence|may (?:have|include)", text, re.I
    )
    if not optional and re.search(r"motor fluctuations?|wearing.off", text, re.I):
        flag("motor_fluctuations", not bool(re.search(r"without|no motor", text, re.I)))
    genes = genes_in(text)
    if genes and not optional and re.search(r"carrier|mutation|variant|positive", text, re.I):
        check("genetics", text, lambda values: bool(genes & genes_in(" ".join(values))) != excluded)
    if re.search(r"Hoehn|H\s*&\s*Y", text, re.I):
        limits = stage_requirement(text)
        if limits and not re.search(r"\b(?:on|off) (?:state|medication)", text, re.I):
            low, high, left, right = limits
            check(
                "hoehn_yahr",
                text,
                lambda v: (
                    (
                        (float(v) >= low if left else float(v) > low)
                        and (float(v) <= high if right else float(v) < high)
                    )
                    != excluded
                ),
            )
        else:
            reasons.append(dict(field="stage at assessment", criterion=text, decision="check_with_team"))
    if not excluded and re.search(
        r"(?:stable (?:dose|medication|treatment)|responsiveness to levodopa|limited prior exposure|doparesponsive|dyskinesia|dysphagia|functional constipation|neurocognitive|(?:MoCA|MMSE|MATTIS)\b|exercise program|scheduled for|unaided vision|seen at the|ambulat\w* independently|walk independently|not exercising regularly)",
        text,
        re.I,
    ):
        reasons.append(dict(field="additional screening", criterion=text, decision="check_with_team"))
    dur = re.search(
        r"(?:within|at most|at least|less than|more than|≤|≥)\s*(?:the (?:past|last) )?(\d+)\s*years?",
        text,
        re.I,
    )
    if dur and re.search(r"diagnos|disease duration", text, re.I):
        year = (today or date.today()).year

        def duration(v):
            years = year - int(v)
            bound = int(dur[1])
            prefix = dur[0].lower()
            if prefix.startswith(("at least", "≥")):
                return years >= bound
            if prefix.startswith("more than"):
                return years > bound
            if prefix.startswith("less than"):
                return years < bound
            return years <= bound

        if str(p.get("diagnosis_year", "")).isdigit() and year - int(p["diagnosis_year"]) == int(dur[1]):
            reasons.append(dict(field="exact diagnosis date", criterion=text, decision="check_with_team"))
        else:
            check("diagnosis_year", text, lambda v: duration(v) != excluded)


def trial_fit(t, profile=None, today=None):
    p = config.profile() if profile is None else profile
    reasons = []

    def check(field, criterion, predicate):
        v = p.get(field)
        unknown = not config.known(v) or isinstance(v, list) and (not v or "unknown" in v)
        try:
            decision = (
                "check_with_team" if unknown else "likely_eligible" if predicate(v) else "likely_excluded"
            )
        except (TypeError, ValueError):
            decision = "check_with_team"
        reasons.append(dict(field=field, criterion=criterion, decision=decision))

    lo, hi = age_years(t.min_age), age_years(t.max_age)
    if lo is not None or hi is not None:
        check(
            "age",
            f"{t.min_age or 'Any age'} – {t.max_age or 'no maximum'}",
            lambda v: (lo is None or v >= lo) and (hi is None or v <= hi),
        )
    if t.sex in ("FEMALE", "MALE"):
        check("sex", t.sex, lambda v: v.upper() == t.sex)
    inc, exc = split_eligibility(t.eligibility)
    for excluded, block in ((False, inc), (True, exc)):
        for line in block.splitlines():
            text = line.strip(" *-\t")
            if not text:
                continue

            _assess_criterion(text, excluded, p, today, reasons, check)
    if not reasons or not any(config.known(p.get(k)) for k in ("age", "sex", "diagnosis_year")):
        reasons.append(
            dict(
                field="eligibility",
                criterion="Confirm the participation criteria with the study team.",
                decision="check_with_team",
            )
        )
    return next(
        label
        for label in ("likely_excluded", "check_with_team", "likely_eligible")
        if any(r["decision"] == label for r in reasons)
    ), reasons
