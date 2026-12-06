"""ClinicalTrials.gov API v2."""

from __future__ import annotations

from datetime import date
from typing import Any, Iterator

from .. import config
from ..http import get_json
from ..models import Trial

STUDIES = "https://clinicaltrials.gov/api/v2/studies"


def search(
    condition: str = config.CTGOV_CONDITION,
    *,
    max_results: int | None = None,
    since: date | None = None,
    page_size: int = 100,
) -> Iterator[Trial]:
    token, produced = None, 0
    tokens = set()
    expected = None
    while True:
        params = {
            "query.cond": condition,
            "pageSize": page_size,
            "format": "json",
            "fields": "ProtocolSection,HasResults",
        }
        if since:
            params["filter.advanced"] = f"AREA[LastUpdatePostDate]RANGE[{since.isoformat()},MAX]"
        if token:
            params["pageToken"] = token
        else:
            params["countTotal"] = "true"
        data = get_json(STUDIES, params)
        if expected is None and "totalCount" in data:
            expected = int(data["totalCount"])
        for study in data["studies"]:
            yield parse_study(study)
            produced += 1
            if max_results is not None and produced >= max_results:
                return
        token = data.get("nextPageToken")
        if not token:
            if expected is not None and produced < expected:
                raise ValueError(f"Registry cursor ended after {produced} of {expected} studies")
            return
        if token in tokens:
            raise ValueError("Registry cursor repeated before end of results")
        tokens.add(token)


def fetch(nct_id: str) -> Trial:
    return parse_study(get_json(f"{STUDIES}/{nct_id}", {"format": "json"}))


def _date(module: dict, key: str) -> str | None:
    return (module.get(key) or {}).get("date")


def _contact(c: dict[str, Any]) -> dict[str, str]:
    return {k: c[k] for k in ("name", "role", "phone", "phoneExt", "email") if c.get(k)}


def parse_study(study: dict[str, Any]) -> Trial:
    p = study.get("protocolSection", {})
    ident = p.get("identificationModule", {})
    status = p.get("statusModule", {})
    design = p.get("designModule", {})
    elig = p.get("eligibilityModule", {})
    cl = p.get("contactsLocationsModule", {})
    locations = []
    for loc in cl.get("locations", []):
        geo = loc.get("geoPoint") or {}
        locations.append(
            {
                "facility": loc.get("facility", ""),
                "city": loc.get("city", ""),
                "state": loc.get("state", ""),
                "zip": loc.get("zip", ""),
                "country": loc.get("country", ""),
                "status": loc.get("status", ""),
                "lat": geo.get("lat"),
                "lon": geo.get("lon"),
                "contacts": [_contact(c) for c in loc.get("contacts", [])],
            }
        )
    return Trial(
        nct_id=ident.get("nctId", ""),
        title=ident.get("briefTitle", ""),
        official_title=ident.get("officialTitle", ""),
        acronym=ident.get("acronym", ""),
        status=status.get("overallStatus", "UNKNOWN"),
        phases=design.get("phases", []) or [],
        study_type=design.get("studyType", ""),
        conditions=p.get("conditionsModule", {}).get("conditions", []),
        interventions=[
            {
                "type": i.get("type", ""),
                "name": i.get("name", ""),
                "description": i.get("description", ""),
                "aliases": i.get("otherNames", []),
            }
            for i in p.get("armsInterventionsModule", {}).get("interventions", [])
        ],
        summary=p.get("descriptionModule", {}).get("briefSummary", ""),
        why_stopped=status.get("whyStopped", ""),
        has_results=bool(study.get("hasResults")),
        design=design.get("designInfo", {}),
        eligibility=elig.get("eligibilityCriteria", ""),
        min_age=elig.get("minimumAge"),
        max_age=elig.get("maximumAge"),
        sex=elig.get("sex"),
        healthy_volunteers=elig.get("healthyVolunteers"),
        start_date=_date(status, "startDateStruct"),
        completion_date=_date(status, "completionDateStruct") or _date(status, "primaryCompletionDateStruct"),
        last_update=_date(status, "lastUpdatePostDateStruct"),
        sponsor=(p.get("sponsorCollaboratorsModule", {}).get("leadSponsor") or {}).get("name", ""),
        enrollment=(design.get("enrollmentInfo") or {}).get("count"),
        central_contacts=[_contact(c) for c in cl.get("centralContacts", [])],
        locations=locations,
    )
