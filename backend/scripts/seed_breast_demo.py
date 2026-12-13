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
    p = client.post("/v1/patients", json=case["patient"], headers=screener_h)
    p.raise_for_status()
    pid = p.json()["id"]

    consent = client.post(
        f"/v1/patients/{pid}/image-consents",
        json={"evidence_ref": str(uuid4())},
        headers=screener_h,
    )
    consent.raise_for_status()

    enc = client.post(
        "/v1/encounters",
        json={"patient_id": pid, "location_code": case["location_code"]},
        headers=screener_h,
    )
    enc.raise_for_status()
    eid = enc.json()["id"]

    prof = client.put(
        f"/v1/patients/{pid}/breast-profile",
        json=case["breast_profile"],
        headers=clinician_h,
    )
    prof.raise_for_status()

    portal = client.post(
        f"/v1/patients/{pid}/portal-account",
        json={"password": case["portal_demo_password"]},
        headers=admin_h,
    )
    portal.raise_for_status()

    return {
        "case_code": case["case_code"],
        "patient_id": pid,
        "encounter_id": eid,
        "consent_id": consent.json()["id"],
        "portal_username": portal.json()["username"],
        "lesion_nature": prof.json()["lesion_nature"],
        "management_stage": prof.json()["management_stage"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--cases",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "docs" / "demo-cases-breast-v1.json",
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
