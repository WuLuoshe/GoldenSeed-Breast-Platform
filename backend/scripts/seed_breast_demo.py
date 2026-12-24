"""Seed benign, malignant, and pending simulated breast tumor demo cases into the local Python backend."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from uuid import uuid4

import httpx

from scripts.configure import STAFF_NAMES, staff_environment, staff_passwords


def login(client: httpx.Client, username: str, password: str) -> dict[str, str]:
    r = client.post("/v1/auth/token", json={"username": username, "password": password})
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def seed_case(
    client: httpx.Client,
    screener_h: dict[str, str],
    clinician_h: dict[str, str],
    admin_h: dict[str, str],
    case: dict,
) -> dict:
    # Match the same simulated patient as demo_session. Never reset a reviewed profile.
    template = case["patient"]
    people = client.get("/v1/workflow/patients", headers=admin_h)
    people.raise_for_status()
    existing = None
    for person in people.json():
        if person["age"] != template["age"] or person["sex"] != template["sex"]:
            continue
        timeline = client.get(f"/v1/patients/{person['id']}/timeline", headers=admin_h)
        timeline.raise_for_status()
        if timeline.json()["patient"]["risk_factors"] == template["risk_factors"]:
            existing = person
            break

    consent_id = None
    if existing:
        pid = existing["id"]
        profile = existing["profile"]
        visits = timeline.json()["encounters"]
    else:
        p = client.post("/v1/patients", json=template, headers=screener_h)
        p.raise_for_status()
        pid = p.json()["id"]
        profile = {}
        visits = []
        consent = client.post(
            f"/v1/patients/{pid}/image-consents",
            json={"evidence_ref": str(uuid4())},
            headers=screener_h,
        )
        consent.raise_for_status()
        consent_id = consent.json()["id"]

    if visits:
        eid = visits[0]["id"]
    else:
        enc = client.post("/v1/encounters", headers=admin_h,
                          json={"patient_id": pid, "location_code": case["location_code"]})
        enc.raise_for_status()
        eid = enc.json()["id"]

    if not profile.get("is_initialized"):
        prof = client.put(f"/v1/patients/{pid}/breast-profile", json=case["breast_profile"], headers=clinician_h)
        prof.raise_for_status()
        profile = prof.json()

    portal = client.post(
        f"/v1/patients/{pid}/portal-account",
        json={"password": case["portal_demo_password"]},
        headers=admin_h,
    )
    if portal.status_code == 409 and portal.json()["detail"]["code"] == "PORTAL_ACCOUNT_EXISTS":
        username = None
    else:
        portal.raise_for_status()
        username = portal.json()["username"]

    return {
        "case_code": case["case_code"],
        "patient_id": pid,
        "encounter_id": eid,
        "consent_id": consent_id,
        "portal_username": username,
        "lesion_nature": profile["lesion_nature"],
        "management_stage": profile["management_stage"],
    }


def _default_cases_path() -> Path:
    for parent_index in (2, 1):
        candidate = Path(__file__).resolve().parents[parent_index] / "docs" / "demo-cases-breast-v1.json"
        if candidate.is_file():
            return candidate
    return Path(__file__).resolve().parents[2] / "docs" / "demo-cases-breast-v1.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--cases",
        type=Path,
        default=_default_cases_path(),
    )
    args = parser.parse_args()

    env = staff_environment()
    passwords = staff_passwords(env, STAFF_NAMES)
    payload = json.loads(args.cases.read_text(encoding="utf-8"))

    with httpx.Client(base_url=args.url, timeout=20.0) as client:
        health = client.get("/health")
        health.raise_for_status()
        screener_h = login(client, "screener", passwords["screener"])
        clinician_h = login(client, "clinician", passwords["clinician"])
        admin_h = login(client, "admin", passwords["admin"])
        seeded = [seed_case(client, screener_h, clinician_h, admin_h, item) for item in payload["cases"]]
    print(json.dumps({"status": "ok", "seeded_cases": seeded}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
