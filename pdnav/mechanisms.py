"""Editable PD taxonomy and evidence rules. Matches are retained for audit."""
from dataclasses import dataclass
from datetime import date
import re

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
    mechanism("asyn_aggregation","α-Synuclein aggregation & spread","Studies of protein misfolding, aggregation and propagation.",
              r"(?:α|alpha)[ -]?synuclein.{0,35}?(?:aggregat\w*|spread|fibril\w*|misfold\w*|propagat\w*)",
              "minzasolmin|UCB0599|anle138b|buntanetap|posiphen|ANVS401"),
    mechanism("asyn_immunity","α-Synuclein immunotherapy","Antibodies and vaccines targeting α-synuclein.",
              r"(?:α|alpha)[ -]?synuclein.{0,30}?(?:immunotherap\w*|vaccin\w*|antibod\w*)",
              "prasinezumab|PRX002|RO7046015|cinpanemab|BIIB054|UB-312|ACI-7104"),
    mechanism("lrrk2","LRRK2 kinase / LRRK2 lowering","Inhibiting LRRK2 activity or lowering its expression.",r"\bLRRK2\b|leucine.rich repeat kinase 2","BIIB122|DNL151|BIIB094|ION859"),
    mechanism("lysosome","GBA1 / lysosome / autophagy","Lysosomal function and cellular waste clearance.",r"\bGBA1?\b|lysosom\w*|autophag\w*|glucocerebrosidase","ambroxol|venglustat|BIA 28-6156"),
    mechanism("mitochondria","Mitochondria & PINK1–Parkin","Mitochondrial quality control and mitophagy.",r"mitochondri\w*|mitophag\w*|\b(?:PINK1|Parkin|PRKN)\b"),
    mechanism("oxidative","Oxidative stress & iron","Iron handling and oxidative injury.",r"oxidative stress|iron chelat\w*|iron overload|ferroptosis","deferiprone"),
    mechanism("neuroinflammation","Neuroinflammation & immune modulation","Immune responses and glial activation.",r"neuroinflamm\w*|microglial? activation|immunomodulat\w*"),
    mechanism("glp1","GLP-1 / insulin signalling","Incretin and insulin pathways.",r"GLP[- ]?1\b|glucagon.like peptide|insulin signal\w*","exenatide|lixisenatide|NLY01"),
    mechanism("calcium","Calcium channels & urate","Calcium-channel and urate-directed interventions.",r"calcium channel\w*|\burate\b","isradipine|inosine"),
    mechanism("cabl","c-Abl kinase inhibition","Studies targeting Abelson tyrosine kinase.",r"\bc[- ]abl\b","nilotinib|risvodetinib|IkT-148009"),
    mechanism("gene_therapy","Neurotrophic & gene therapy","Neurotrophic factors and gene delivery.",r"neurotroph\w*|gene therap\w*|\bGDNF\b","AB-1005|AAV2-GDNF"),
    mechanism("cell","Cell replacement","Transplantation and dopaminergic cell replacement.",r"cell replacement|cell transplant\w*|dopaminergic progenitor\w*","bemdaneprocel"),
    mechanism("gut","Gut–brain axis & microbiome","Gut microbes and their interactions with the nervous system.",r"gut[– -]brain|microbiom\w*|microbiota"),
    mechanism("genetics","Genetics","Inherited variants and genetic architecture.",r"\b(?:LRRK2|GBA1?|PRKN|SNCA|PINK1|PARK7|VPS35)\b|genetic\w*"),
    mechanism("biomarkers","Biomarkers & early diagnosis","Markers of disease and early detection.",r"biomarker\w*|seed amplification assay|DaTscan|\bNfL\b|neurofilament light|skin biops\w*",kind="biomarker"),
    mechanism("symptomatic","Symptomatic, device & rehabilitation","Medicines, devices and rehabilitation for symptoms.",r"\blevodopa\b|dopamine agonist\w*|MAO[- ]?B|COMT inhibitor\w*|\bDBS\b|deep brain stimulation|focused ultrasound|exercise|physiotherap\w*",
              "ABBV-951|foslevodopa|foscarbidopa|ND0612|apomorphine|istradefylline|KW-6002|tavapadon|PF-06649751|CVL-751",kind="symptomatic"),
)
BY_ID = {m.id:m for m in TAXONOMY}


def agent_pattern(name):
    return r"\b" + re.sub(r"[ -]+", "[- ]?", re.escape(name).replace(r"\-", "-").replace(r"\ ", " ")) + r"\b"


_PATTERNS = {m.id: re.compile("|".join([*m.patterns, *(agent_pattern(a) for a in m.agents)]), re.I) for m in TAXONOMY}


def tag_text(text):
    matches = {}
    for mid, pattern in _PATTERNS.items():
        hits = list(dict.fromkeys(m.group() for m in pattern.finditer(text)))
        if hits:
            matches[mid] = hits[:8]
    return matches


GENES = r"\b(?:LRRK2|GBA1?|PRKN|PARK2|SNCA|PINK1|PARK7|VPS35)\b"
CATEGORY_LABELS = {"genetic_pd":"Genetic PD","early_onset":"Early onset","prodromal":"Prodromal","general_pd":"General PD"}
FIT_LABELS = {"likely_eligible":"Likely eligible","check_with_team":"Check with the study team","likely_excluded":"Likely excluded"}


def article_category(text):
    for category, pattern in (("genetic_pd",GENES),("early_onset",r"(young|early)[ -]onset|\bYOPD\b"),
                              ("prodromal",r"prodromal|\bRBD\b|hyposmia|at.risk|REM sleep behavio[u]?r disorder")):
        if re.search(pattern,text,re.I):
            return category
    return "general_pd"


def matches_profile(article, profile):
    if article.category == "general_pd":
        return True
    if article.category == "early_onset":
        return config.known(profile.get("onset_age")) and float(profile["onset_age"]) < 50
    if article.category == "genetic_pd":
        return bool(set(re.findall(GENES, article.text.upper())) & set(profile.get("genetics", [])))
    return False


EVIDENCE_LABELS = {"clinical":"Clinical trial","human_observational":"Human observational","postmortem":"Human neuropathology",
                   "animal":"Animal model","in_vitro":"Cell / in vitro","review":"Review","other":"Other"}
RULES = [
    ("review",r"systematic review|meta.analysis|\breview\b"),
    ("animal",r"\bmice\b|\bmouse\b|\brats?\b|animal model|drosophila|zebrafish|macaque"),
    ("in_vitro",r"cell line|in vitro|cultured|\biPSCs?\b|induced pluripotent|organoid"),
    ("postmortem",r"post[- ]?mortem|autops\w+|brain bank"),
    ("clinical",r"randomi[sz]ed|placebo[- ]controlled|clinical trial|\bphase (?:[1234]|I{1,3}|IV)\b|open[- ]label"),
    ("human_observational",r"\bpatients?\b|cohort|participants|case reports?|case series|registry"),
]


def evidence(text, pub_types):
    for block in (" ".join(pub_types),text):
        for label, pattern in RULES:
            hit = re.search(pattern, block,re.I)
            if hit:
                return label,hit.group()
    return "other",""


def classify_evidence(text,pub_types):
    return evidence(text,pub_types)[0]


OUTCOMES = {
    "negative":r"did not (?:significantly )?(?:improve|meet|reduce|slow|differ)|no (?:statistically )?significant (?:benefit|difference|improvement|effect)|failed to meet|no benefit|no improvement",
    "positive":r"significantly (?:improved|reduced|increased survival|slowed)|improved (?:motor|survival)|reduced (?:motor deficits|neuronal loss)|met (?:its |the )?primary (?:end\s?point|outcome)",
    "safety":r"well[- ]tolerated|generally safe|acceptable safety|safety concerns?|dose.limiting toxicity",
}


def classify_article(a):
    a.category = article_category(a.text)
    a.evidence,a.evidence_text = evidence(a.title+" "+a.abstract,a.pub_types)
    a.kind = "lab" if a.evidence in ("animal","in_vitro","postmortem") else "clinical"
    a.outcome,a.outcome_text = "unclear",""
    if a.evidence not in ("clinical","animal","in_vitro") or re.search(r"\bprotocol\b",a.title,re.I):
        return
    hits = {}
    for sentence in re.split(r"(?<=[.!?])\s+|\n", a.abstract or a.title):
        for label,pattern in OUTCOMES.items():
            if re.search(pattern,sentence,re.I):
                hits.setdefault(label,sentence.strip())
    if hits:
        a.outcome = "mixed" if "positive" in hits and "negative" in hits else next(k for k in OUTCOMES if k in hits)
        a.outcome_text = " ".join(dict.fromkeys(hits.values()))


def age_years(value):
    m = re.match(r"(\d+(?:\.\d+)?)\s*(year|month|week|day)",value or "",re.I)
    return float(m[1]) / {"year":1,"month":12,"week":52,"day":365}[m[2].lower()] if m else None


def trial_fit(t, profile=None, today=None):
    p = config.profile() if profile is None else profile
    reasons = []

    def check(field, criterion, predicate):
        v = p.get(field)
        unknown = not config.known(v) or isinstance(v,list) and (not v or "unknown" in v)
        decision = "check_with_team" if unknown else "likely_eligible" if predicate(v) else "likely_excluded"
        reasons.append(dict(field=field,criterion=criterion,decision=decision))

    lo,hi = age_years(t.min_age),age_years(t.max_age)
    if lo is not None or hi is not None:
        check("age",f"{t.min_age or 'Any age'} – {t.max_age or 'no maximum'}",lambda v:(lo is None or v>=lo) and (hi is None or v<=hi))
    if t.sex in ("FEMALE","MALE"):
        check("sex",t.sex,lambda v:v.upper()==t.sex)
    inc,exc = split_eligibility(t.eligibility)
    for excluded, block in ((False,inc),(True,exc)):
        for line in block.splitlines():
            text = line.strip(" *-\t")
            if not text:
                continue
            def flag(field, required):
                check(field,text,lambda value: value == (required != excluded))

            if re.search(r"\bDBS\b|deep brain stimulation|neurosurgery|focused ultrasound",text,re.I):
                if excluded or re.search(r"prior|history|previous|without|no ",text,re.I):
                    flag("dbs",not bool(re.search(r"without|no (?:prior|previous)",text,re.I)))
            if re.search(r"de novo|untreated|drug.na.ve|not (?:taking|on) levodopa|levodopa.na.ve",text,re.I):
                # Levodopa status alone cannot establish treatment-naivety.
                check("on_levodopa",text,lambda v:bool(v)==excluded)
                if not excluded and p.get("on_levodopa") is False and not re.search(r"not (?:taking|on) levodopa",text,re.I):
                    reasons.append(dict(field="treatment history",criterion=text,decision="check_with_team"))
            if re.search(r"motor fluctuations?|wearing.off",text,re.I):
                flag("motor_fluctuations",not bool(re.search(r"without|no motor",text,re.I)))
            genes = set(re.findall(GENES,text.upper()))
            if genes and re.search(r"carrier|mutation|variant|positive",text,re.I):
                check("genetics",text,lambda values:bool(genes & {v.upper() for v in values}) != excluded)
            if re.search(r"Hoehn|H\s*&\s*Y",text,re.I):
                nums = list(map(float,re.findall(r"\d+(?:\.\d+)?",text)))
                if nums:
                    low,high = (nums[0],nums[1]) if len(nums)>1 else (0,nums[0]) if re.search(r"≤|or less|or lower|up to|at most",text,re.I) else (nums[0],nums[0])
                    check("hoehn_yahr",text,lambda v:(low<=float(v)<=high)!=excluded)
            dur = re.search(r"(?:within|at most|at least|less than|more than|≤|≥)\s*(?:the (?:past|last) )?(\d+)\s*years?",text,re.I)
            if dur and re.search(r"diagnos|disease duration",text,re.I):
                year = (today or date.today()).year
                def duration(v):
                    years = year-int(v)
                    bound = int(dur[1])
                    prefix = dur[0].lower()
                    if prefix.startswith(("at least","≥")): return years >= bound
                    if prefix.startswith("more than"): return years > bound
                    if prefix.startswith("less than"): return years < bound
                    return years <= bound
                check("diagnosis_year",text,lambda v:duration(v)!=excluded)
    if not reasons or not any(config.known(p.get(k)) for k in ("age","sex","diagnosis_year")):
        reasons.append(dict(field="eligibility",criterion="Confirm the participation criteria with the study team.",decision="check_with_team"))
    return next(label for label in ("likely_excluded","check_with_team","likely_eligible") if any(r["decision"]==label for r in reasons)),reasons
