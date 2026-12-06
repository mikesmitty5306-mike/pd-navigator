"""Read participation criteria independently of the study's background."""
import re

PD = re.compile(r"\b(?:Parkinson(?:['’]s|s['’]?)?(?: disease)?|idiopathic parkinsonism|PD)\b", re.I)


def split_eligibility(text):
    parts = re.split(r"\bexclusion(?:\s+criteria)?\s*:", text or "", maxsplit=1, flags=re.I)
    return parts[0], parts[1] if len(parts) > 1 else ""


def relevant(trial):
    inclusion, _ = split_eligibility(trial.eligibility)
    return any(PD.search(line) and not re.search(
        r"\b(?:without|no|non|absence of|family history of)\s*[-:]?\s*(?:a diagnosis of )?(?:Parkinson|PD\b)", line, re.I)
        for line in inclusion.splitlines())
