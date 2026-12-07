"""Conservative intervention attribution for grading. Topic tags still drive discovery."""

import re

from . import mechanisms as mech

DIRECTIONS = ("positive", "negative", "mixed")

# These terms name interventions themselves. Other topic words (e.g. LRRK2)
# need an action such as "LRRK2 inhibitor" or "inhibition of LRRK2".
MODALITIES = {
    "oxidative": r"iron chelat\w*",
    "asyn_immunity": r"(?:anti[- ](?:α|alpha)[- ]synuclein|(?:α|alpha)[- ]synuclein) (?:antibod\w*|vaccin\w*|immunotherap\w*)",
    "gene_therapy": r"gene therap\w*|AAV2[- ]GDNF",
    "cell": r"(?:dopaminergic )?(?:cell replacement|cell transplant\w*|dopaminergic progenitor cells?)",
    "gut": r"(?:faecal|fecal|gut microbiota) (?:microbiota )?transplant\w*",
    "symptomatic": mech.BY_ID["symptomatic"].patterns[0],
}
ACTION = r"(?:inhibit(?:or|ion)|agonist|antagonist|activat(?:or|ion)|modulat(?:or|ion)|enhanc(?:er|ement)|induc(?:er|tion)|chelator|lowering|knockdown|silencing|blockade|stimulation|targeted (?:drug|therapy|agent))s?"
PREFIX = (
    r"(?:target(?:s|ing)|inhibit(?:s|ing)|activat(?:es|ing)|modulat(?:es|ing)|silenc(?:es|ing)|block(?:s|ing)|"
    + ACTION
    + r" of)"
)
ARM = {}
for m in mech.TAXONOMY:
    target = "(?:" + "|".join(m.patterns) + ")"
    if m.id == "genetics":
        target = r"genetic"
    names = [mech.agent_pattern(a) for a in m.agents]
    names += [rf"{target}(?: kinase| receptor)?[- ]{ACTION}\b", rf"\b{PREFIX} (?:the )?{target}"]
    if m.id in MODALITIES:
        names.append(MODALITIES[m.id])
    ARM[m.id] = re.compile("|".join(names), re.I)

# Match the object of an administration or study verb, or the subject of a result.
GIVEN = re.compile(
    r"\b(?:received|receiving|administered|given|treated with|assigned to|randomi[sz]ed to|"
    r"tested|testing|evaluated|evaluating|investigated|investigating|trial of|"
    r"(?:effect\w*|efficacy|safety|tolerability|treatment|therapy) (?:of|with)|interventions?\s*:)\s*"
    r"(?:(?:a|an|the|selective|novel|oral|daily|intravenous|investigational|potent)\s+|[\d.]+\s*mg (?:of )?)*$",
    re.I,
)
RESULT_SUBJECT = re.compile(
    r"^[\s,)]*(?:(?:treatment|therapy|administration|monotherapy|group|arm|significantly|also|did|not)\s+)*"
    r"(?:improv|reduc|increas|slow|prevent|block|restor|fail|met\b|differ|was (?:given|administered|tested|well tolerated))",
    re.I,
)
PD_GROUP = re.compile(
    r"\b(?:(?:patients?|participants?|people|persons?) with (?:early |advanced )?(?:PD\b|Parkinson)|(?:PD|Parkinson.s disease) patients?\b)",
    re.I,
)
PRIOR = re.compile(r"\b(?:previous(?:ly)?|prior (?:study|studies|trial)|has been shown|background:)", re.I)
HEALTHY = re.compile(
    r"\bhealthy[- ](?:adult |human |male |female |young |older )*(?:volunteers?|participants?|subjects?|adults?|men|women|individuals?)\b",
    re.I,
)
SAFETY_ENDPOINT = re.compile(
    r"\b(?:safety|tolerability|toxicities|toxicity|side effects?|adverse (?:events?|effects?|reactions?))\b",
    re.I,
)
EFFICACY_ENDPOINT = re.compile(
    r"\b(?:efficacy|motor|gait|symptoms?|progression|survival|neurodegeneration|UPDRS)\b", re.I
)
# Tie the direction to the symptom itself. A progression endpoint can move in
# the opposite direction in the very same sentence.
SYMPTOM_BURDEN = (
    r"(?:motor (?:scores?|deficits?|symptoms?|fluctuations?)|(?:non[- ]motor )?symptoms?|"
    r"tremor|rigidity|stiffness|bradykinesia|dyskinesia|off[- ]time|(?:MDS[- ])?UPDRS(?:[- ]III)?(?: scores?)?)"
)
FUNCTION = r"(?:motor function|gait|walking|balance|mobility)"
SYMPTOM = rf"(?:{SYMPTOM_BURDEN}|{FUNCTION})"
SYMPTOM_CHANGE = re.compile(
    rf"\b(?P<negative>(?:did not (?:significantly )?(?:improve|reduce)|failed to (?:improve|reduce)|"
    rf"no (?:significant )?(?:improvement|difference|change) in|worsened) (?:the )?{SYMPTOM}|"
    rf"reduced {FUNCTION}|{SYMPTOM} (?:was |were )?(?:unchanged|did not improve|worsened))\b|"
    rf"\b(?:(?:improved|restored) (?:the )?{SYMPTOM}|(?:reduced|relieved) (?:daily )?{SYMPTOM_BURDEN}|"
    rf"{SYMPTOM} (?:was |were )?(?:significantly )?improved)\b",
    re.I,
)


def symptom_directions(clause):
    return {"negative" if hit["negative"] else "positive" for hit in SYMPTOM_CHANGE.finditer(clause)}


GENERIC_RESULT = re.compile(
    r"^(?:(?:results?|conclusions?)\s*:\s*)?(?:there (?:was|were)\b|no\b|(?:did not|significantly|improved|reduced|met|failed)\b|"
    r"(?:the |our )?(?:treatment|intervention|study drug|drug|trial|study|primary|motor|scores?|patients?|participants?|groups?|we)\b)",
    re.I,
)
CLAUSES = re.compile(r"(?<=[.!?])\s+|[;\n]|,?\s+(?:whereas|but|while)\s+", re.I)


def _given_before(phrase, hit):
    before = phrase[: hit.start()].rstrip()
    if GIVEN.search(before + " "):
        return True
    # Resolve the named drug in "received XYZ, which inhibits LRRK2".
    qualifier = re.search(r"(?:,\s*(?:which|that|an?)|\()\s*(?:selective|novel)?$", before, re.I)
    if qualifier:
        before = before[: qualifier.start()].rstrip()
    elif not re.match(r"target|inhibit|activat|modulat|silenc|block", hit[0], re.I):
        return False
    name = re.search(r"\b(?:compound |drug |agent )?[\w-]+$", before, re.I)
    return bool(name and GIVEN.search(before[: name.start()].strip() + " "))


def _administered(phrase, mid):
    return any(_given_before(phrase, hit) for hit in ARM[mid].finditer(phrase))


def _tested(phrase, mid, *, title=False):
    for hit in ARM[mid].finditer(phrase):
        before, after = phrase[: hit.start()].strip(), phrase[hit.end() :]
        if _given_before(phrase, hit) or RESULT_SUBJECT.match(after):
            return True
        if re.search(r"\b(?:by|through|via)$", before, re.I):
            return True
        if (
            title
            and re.fullmatch(r"(?:(?:a|an|the|novel|selective|oral)\s*)*", before, re.I)
            and re.match(r"^\s*(?:$|[.:(]|in\b|for\b|versus\b|vs\b)", after, re.I)
        ):
            return True
    return False


def _safety_only(text):
    return SAFETY_ENDPOINT.search(text) and not EFFICACY_ENDPOINT.search(text)


def _split_findings(clause, mids):
    pieces = re.split(r"\s+and\s+", clause, flags=re.I)
    if (
        len(pieces) > 1
        and all(any(re.search(pattern, p, re.I) for pattern in mech.OUTCOMES.values()) for p in pieces)
        and any(_tested(p, mid) for p in pieces[1:] for mid in mids)
    ):
        return pieces
    return [clause]


def paper_results(title, abstract, outcome, mids, evidence=None):
    """Return the evidence disposition for each topical tag, including older stored records."""
    directional = outcome in DIRECTIONS
    if not directional and (
        "symptomatic" not in mids
        or evidence not in ("clinical", "animal", "in_vitro")
        or re.search(r"\bprotocol\b", title, re.I)
        or not SYMPTOM_CHANGE.search(abstract or title)
    ):
        return dict.fromkeys(mids, outcome)
    healthy = HEALTHY.search(title + " " + abstract)
    if healthy and not PD_GROUP.search(abstract):
        return {mid: "healthy volunteers" if directional or mid == "symptomatic" else outcome for mid in mids}

    # Structured abstracts can quote several prior results in the background.
    # Keep the current study starting with its objective or methods.
    study = re.sub(
        r"\bbackground\s*:.*?(?=\b(?:objectives?|aims?|methods?(?: and materials)?|"
        r"design|interventions?|results?)\s*:)",
        "",
        abstract or title,
        flags=re.I | re.S,
    )
    clauses = [s.strip() for s in CLAUSES.split(study) if s.strip() and not PRIOR.search(s)]
    # Prefer explicit administration in the study to an intervention named in the title.
    # Separate coordinated findings when each side reports its own outcome.
    clauses = [piece for clause in clauses for piece in _split_findings(clause, mids)]
    methods = {mid for mid in mids if any(_administered(s, mid) for s in clauses)}
    studied = methods or {mid for mid in mids if _tested(title, mid, title=True)}
    safety_study = _safety_only(title) or any(
        _safety_only(clause)
        and re.search(
            r"\b(?:aim|objective|primary|assess\w*|evaluat\w*|test\w*|investigat\w*)\b", clause, re.I
        )
        for clause in clauses
    )
    hits = {mid: set() for mid in mids}
    safety_only = False
    for clause in clauses:
        directions = {k for k in ("positive", "negative") if re.search(mech.OUTCOMES[k], clause, re.I)}
        symptoms = symptom_directions(clause) if "symptomatic" in mids else set()
        if not directions and not symptoms:
            continue
        if healthy and (HEALTHY.search(clause) or not PD_GROUP.search(clause)):
            continue
        if _safety_only(clause) or (safety_study and not EFFICACY_ENDPOINT.search(clause)):
            safety_only = True
            continue
        direct = {mid for mid in mids if _tested(clause, mid)}
        attributed = direct or (studied if len(studied) == 1 and GENERIC_RESULT.match(clause) else set())
        for mid in attributed:
            if mid == "symptomatic":
                if len(attributed) == 1:
                    hits[mid].update(symptoms)
            elif directional:
                hits[mid].update(directions)

    return {
        mid: "mixed"
        if len(found) == 2
        else next(iter(found))
        if found
        else outcome
        if not directional
        else "safety"
        if safety_only
        else "reading only"
        for mid, found in hits.items()
    }


def _describes_arm(clause, name, mid):
    for hit in ARM[mid].finditer(clause):
        before = clause[: hit.start()].strip()
        if not before or before.casefold() == name.casefold() or _given_before(clause, hit):
            return True
        if re.search(r"\b(?:is|as) (?:a |an )?(?:selective |potent )?$", before + " ", re.I):
            return True
    return False


def trial_mechanisms(trial, mids):
    if _safety_only(trial.title):
        return set()
    if HEALTHY.search(trial.title) or (
        HEALTHY.search(trial.summary) and not PD_GROUP.search(trial.title + " " + trial.summary)
    ):
        return set()
    return intervention_mechanisms(trial, mids)


def intervention_mechanisms(trial, mids):
    """Attribute interventions to their mechanisms, including in safety studies."""
    if trial.study_type != "INTERVENTIONAL":
        return set()
    matched = set()
    for arm in trial.interventions:
        name = arm.get("name", "")
        if re.search(r"\b(?:placebo|sham)\b", name, re.I) or arm.get("type") == "DIAGNOSTIC_TEST":
            continue
        # A population or endpoint qualifier in an arm name is not its target.
        names = [
            re.split(r"\s+(?:in|for patients|versus|vs\.?)\s+", n, maxsplit=1, flags=re.I)[0]
            for n in (name, *arm.get("aliases", []))
        ]
        clauses = CLAUSES.split(arm.get("description", ""))
        for mid in mids:
            if any(
                ARM[mid].search(n)
                or (mid != "genetics" and re.fullmatch(mech.BY_ID[mid].patterns[0], n, re.I))
                for n in names
            ):
                matched.add(mid)
            elif any(_describes_arm(clause, name, mid) for clause in clauses):
                matched.add(mid)
    if trial.max_phase == 4 and "symptomatic" in matched:
        return {"symptomatic"}
    return matched
