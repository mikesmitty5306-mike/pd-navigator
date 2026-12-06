"""Distinguish the enrollment population from background and exclusion text."""

import re

PD = re.compile(
    r"\b(?:Parkinson(?:['’]s|s['’]?)?\s+disease|idiopathic parkinsonism|PD)\b|\bParkinson['’]s\b", re.I
)
OTHER = re.compile(
    r"multiple system atrophy|progressive supranuclear palsy|dementia with lewy bodies|essential tremor|\b(?:MSA|PSP|DLB)\b",
    re.I,
)
EXCL = re.compile(
    r"(?:^|\n)\s*(?:key\s+)?exclusion(?:\s+criteria)?\s*[:：]?[ \t]*(?:\n|$)|\bexclusion criteria\s*[:：]",
    re.I,
)


def split_eligibility(text):
    parts = EXCL.split(text or "", maxsplit=1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def relevant(trial):
    inclusion, _ = split_eligibility(trial.eligibility)
    for line in inclusion.splitlines():
        if not PD.search(line):
            continue
        if re.search(
            r"\b(?:without|no|non|absence of|family history of)\s*[-:]?\s*(?:a diagnosis of )?(?:Parkinson|PD\b)|(?:PD|Parkinson.s disease)\s+(?:excluded|ruled out)",
            line,
            re.I,
        ):
            continue
        if re.search(r"atypical\s+Parkinson|Parkinson[- ]plus", line, re.I) and not re.search(
            r"idiopathic|\bor PD\b", line, re.I
        ):
            continue
        if (
            OTHER.search(" ".join(trial.conditions))
            and not PD.search(" ".join(trial.conditions))
            and not re.search(
                r"diagnos\w* (?:of|with) (?:idiopathic )?(?:PD|Parkinson)|PD patients|patients with (?:PD|Parkinson)",
                line,
                re.I,
            )
        ):
            continue
        return True
    return False
