"""Local settings. Environment variables take precedence over .env."""

from __future__ import annotations

import os
import tomllib
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
if (APP_DIR / ".env").exists():
    for line in (APP_DIR / ".env").read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip().isidentifier():
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

DATA_DIR = Path(os.getenv("PDNAV_DATA_DIR", APP_DIR / "data"))
DB_PATH = Path(os.getenv("PDNAV_DB_PATH", DATA_DIR / "pdnav.sqlite3"))
EXPORT_PATH = Path(os.getenv("PDNAV_EXPORT", APP_DIR / "dist/pd-navigator.html"))
PROFILE_PATH = Path(os.getenv("PDNAV_PROFILE", APP_DIR / "profile.toml"))
YEAR_FROM = int(os.environ["PDNAV_YEAR_FROM"]) if os.getenv("PDNAV_YEAR_FROM") else None
YEAR_TO = int(os.environ["PDNAV_YEAR_TO"]) if os.getenv("PDNAV_YEAR_TO") else None
PUBLISH_CMD = os.getenv("PUBLISH_CMD", "")
NCBI_API_KEY = os.getenv("NCBI_API_KEY")
NCBI_EMAIL = os.getenv("NCBI_EMAIL")
NCBI_TOOL = "pdnav-research-navigator"
PUBMED_QUERY = """"Parkinson Disease"[MeSH] OR "Parkinson's disease"[tiab] OR "Parkinson disease"[tiab]"""
EUROPEPMC_QUERY = """(TITLE_ABS:"Parkinson's disease" OR TITLE_ABS:"Parkinson disease")"""
CTGOV_CONDITION = "Parkinson Disease"
DISCLAIMER = (
    "Information only. This is not medical advice. Confirm details on ClinicalTrials.gov "
    "and join trials through the study team and your own doctors."
)


def profile():
    if PROFILE_PATH.exists():
        with PROFILE_PATH.open("rb") as f:
            return tomllib.load(f)
    return {}


def known(value):
    return value is not None and value != "" and str(value).lower() not in {"unknown", "none"}


def create_unknown_profile():
    """Create a private profile once, including in a fresh checkout."""
    example = APP_DIR / "profile.example.toml"
    values = tomllib.loads(example.read_text())
    lines = (
        f"{key} = " + ('""' if key == "home_city" else '["unknown"]' if key == "genetics" else '"unknown"')
        for key in values
    )
    try:
        with PROFILE_PATH.open("x") as f:
            f.write("\n".join(lines) + "\n")
        PROFILE_PATH.chmod(0o600)
    except FileExistsError:
        pass
