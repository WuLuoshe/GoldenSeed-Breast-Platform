"""Use API only. Writes no medical data or credentials to stdout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

from app.fixtures import png
from scripts.configure import staff_environment, staff_passwords

ILLUSTRATION_SHA256 = "93fc0120ddc2f438ec173061764c0aeed14d30bb6310926787ae86e8df433388"
# Local catalog identifier for the published illustration and its license.
ILLUSTRATION_EVIDENCE = UUID("59d1fe05-09b9-422b-9f92-08bd143ef006")

def key():
    return uuid4().hex

class HTTP:
    def __init__(self,url):
        parts = urlsplit(url)
        if (parts.scheme != "http" or parts.hostname not in {"127.0.0.1","::1","localhost"}
                or parts.username or parts.password or parts.path not in ("","/") or parts.query or parts.fragment):
            raise ValueError("Demo runner requires a loopback HTTP API URL")
        self.url = url.rstrip("/")
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def __call__(self, method, route, token=None, body=None, headers=None, status=200):
        h = dict(headers or {})
        if token:
            h["Authorization"] = f"Bearer {token}"
        if isinstance(body,dict):
            h["Content-Type"] = "application/json"
            body = json.dumps(body).encode()
        req = Request(self.url+route,data=body,headers=h,method=method)
        try:
            response = self.opener.open(req,timeout=12)
        except HTTPError as err:
            response = err
        with response:
            if response.status != status:
                raise RuntimeError(f"{method} request: expected HTTP {status}, got {response.status}")
            raw = response.read()
            if response.headers.get_content_type() == "application/json":
                return json.loads(raw)
            return raw

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def poll(call, actor, task_id, *, wanted="succeeded"):
    previous = None
    deadline = time.monotonic()+45
    while time.monotonic()<deadline:
        job = call("GET",f"/v1/tasks/{task_id}",actor)
        state = job["status"]
        if state != previous:
            print(f'{job["task_type"]}: {state}', flush=True)
            previous = state
        if state in ("succeeded","failed","cancelled"):
            assert state == wanted, f"Expected task status {wanted}, got {state}"
            return job
        time.sleep(.4)
    raise TimeoutError("Task did not finish in time")

def workflow(call, *, public_path=None, public_evidence=None, expected_provider=None):
    print("health:",call("GET","/health"))
    passwords = staff_passwords(staff_environment(), ("screener", "clinician", "admin"))
    def token(name):
        return call("POST","/v1/auth/token",body={"username":name,"password":passwords[name]})["access_token"]
    screener,doctor,admin = [token(role) for role in ("screener","clinician","admin")]
    def post(path, actor, body, status=201):
        return call("POST",f"/v1/{path}",actor,body,status=status)
    def upload(eid, actor, data, *, site="DEMO_TONGUE", consent_id=None, source="synthetic", media="image/png"):
        query = f"?source={source}" + (f"&anatomical_site={site}" if site else "")
        if consent_id:
            query += f"&consent_id={consent_id}"
        return call("POST",f"/v1/encounters/{eid}/images{query}",actor,data,
                    {"Content-Type":media,"Idempotency-Key":key()},202)
    def dispatch(path, actor, body, status=202):
        return call("POST",f"/v1/tasks/{path}",actor,body,{"Idempotency-Key":key()},status)
    def audited(tid, action):
        rows = call("GET",f"/v1/audit?target_id={tid}",admin)
        found = [a for a in rows if a["action"] == action]
        assert found, f"Missing audit event: {action}"
        return found[0]
    def quality(uploaded):
        print("quality_check:", uploaded["status"])
        job = poll(call,screener,uploaded["task_id"])
        row = call("GET",f"/v1/images/{uploaded['image_id']}",screener)
        assert row["quality_detail"] == job["result"]
        event = audited(uploaded["task_id"],"ai_inference")
        allowed = (expected_provider,) if expected_provider else ("local_stub","hospital_sim")
        assert event["detail"]["provider"] in allowed
        print("audit:",event["action"],event["detail"]["provider"],"image:",row["quality_status"])
        return row
    if public_path:
        data = Path(public_path).read_bytes()
        supported = {ILLUSTRATION_SHA256}
        supported.update(os.getenv("APPROVED_PUBLIC_IMAGE_SHA256","").lower().split())
        digest = hashlib.sha256(data).hexdigest()
        if digest not in supported:
            raise ValueError("Public fixture hash is not approved")
        evidence = public_evidence or (ILLUSTRATION_EVIDENCE if digest == ILLUSTRATION_SHA256 else None)
        if evidence is None:
            raise ValueError("Provide --public-evidence-ref for the approved dataset image")
        person = post("patients",screener,{"age":40,"sex":"unknown"})
        visit = post("encounters",screener,{"patient_id":person["id"]})
        consent = post(f"patients/{person['id']}/image-consents", screener, {"evidence_ref": str(evidence)})
        uploaded = upload(visit["id"],screener,data,source="public",consent_id=consent["id"],
                          media="image/png" if data[:4]==b"\x89PNG" else "image/jpeg")
        row = quality(uploaded)
        assert row["source"] == "public"
        assert row["consent_id"] == consent["id"]
        assert audited(uploaded["task_id"], "ai_inference")["detail"]["image_inputs"] == [
            {"image_id": row["id"], "consent_id": consent["id"]},
        ]
        assert call("GET",f"/v1/images/{row['id']}/content",doctor) == data
        audited(row["id"],"view_image")
        print("public fixture: upload / storage round trip / quality callback / audit OK")
        return
    suffix = key()[:12]
    form,version = f"demo-form-{suffix}", f"demo-rules-{suffix}"
    post("questionnaire-templates",admin,{"version":form,"name":"模拟病史","items":[
        {"linkId":"smoking","type":"boolean"},
        {"linkId":"duration","type":"number"},
        {"linkId":"site_choice","type":"single","options":["tongue","other"]},
        {"linkId":"reported","type":"multiple","options":["pain","ulcer"]},
        {"linkId":"note","type":"text","required":False}]})
    # [ASSUMPTION] Labels and rules are teaching fixtures, without clinical meaning.
    post("rulesets",admin,{"version":version,"rules":[
        {"name":"example-urgent","when":{"image_risk":"high"},"level":"urgent"},
        {"name":"example-priority","when":{"all":[{"history":"smoking"},{"symptom":"pain"}]},"level":"priority"},
        {"name":"example-default","when":None,"level":"routine"}]})
    for idx,(mode,level,followup) in enumerate((
        ("normal","routine","recall"),("normal","priority","surveillance"),("high","urgent","post_treatment"))):
        person = post("patients",screener,{"age":40+idx*12,"sex":"unknown","risk_factors":{"smoking":idx==1}})
        eid = post("encounters",screener,{"patient_id":person["id"],"location_code":"DEMO_SITE"})["id"]
        consent = post(f"patients/{person['id']}/image-consents",screener,{"evidence_ref":str(uuid4())})["id"] if idx==2 else None
        response = post(f"encounters/{eid}/questionnaire-responses",screener,{"template_version":form,
            "answers":{"smoking":idx==1,"duration":4,"site_choice":"tongue","reported":["pain"] if idx else []}})
        if idx == 1:
            dark = upload(eid,screener,png("dark"))
            assert quality(dark)["quality_status"] == "rejected"
            rejection = dispatch("lesion-detection",doctor,{"image_id":dark["image_id"]},409)
            assert rejection["detail"]["code"] == "QUALITY_NOT_PASSED"
            print("rejected image:",rejection["detail"]["code"])
        scan = upload(eid,screener,png(mode),consent_id=consent)
        assert quality(scan)["quality_status"] == "passed"
        detection = dispatch("lesion-detection",doctor,{"image_id":scan["image_id"]})
        assert poll(call,doctor,detection["task_id"])["result"]["simulated"]
        triage = dispatch("triage",doctor,{"encounter_id":eid,"detection_task_id":detection["task_id"],
            "response_id":response["id"],"rule_version":version,"symptoms":["pain"] if idx else [],
            "followup_type":followup})
        result = poll(call,doctor,triage["task_id"])["result"]
        assert result["level"] == level
        timeline = call("GET",f"/v1/patients/{person['id']}/timeline",doctor)
        assert timeline["followups"][0]["followup_type"] == followup
        assert timeline["encounters"][0]["assessments"][0]["rule_version"] == version
        screenings = call("GET", f"/v1/screenings?patient_id={person['id']}&status=assessed", doctor)
        assert [row["id"] for row in screenings["items"]] == [eid]
        detail = call("GET", f"/v1/screenings/{eid}", doctor)
        assert any(row["id"] == scan["image_id"] for row in detail["images"]["items"])
        plans = call("GET", f"/v1/followups?patient_id={person['id']}&status=planned", doctor)
        assert [plan["id"] for plan in plans["items"]] == [result["followup_id"]]
        assert call("GET",f"/v1/images/{scan['image_id']}/content",doctor) == png(mode)
        audited(scan["image_id"],"view_image")
        audited(result["assessment_id"],"triage_assessed")
        audited(result["followup_id"],"followup_created")
        print(f"case {idx+1}: {level}, {followup}, rule {version}; audit persisted")
        if idx == 0:
            assessment_id = result["assessment_id"]
            override_path = f"triage-assessments/{assessment_id}/override"
            decision = {"level": "priority", "reason_code": "DEMO_REVIEW"}
            post(override_path, screener, decision, 403)
            override = post(override_path, doctor, decision)
            assert post(override_path, doctor, decision) == override
            conflict = post(override_path, doctor, decision | {"level": "urgent"}, 409)
            assert conflict["detail"]["code"] == "TRIAGE_OVERRIDE_EXISTS"
            audit_rows = call("GET", f"/v1/audit?target_id={assessment_id}", admin)
            assert sum(event["action"] == "triage_override" for event in audit_rows) == 1
            call("GET", f"/v1/patients/{person['id']}/export", doctor, status=403)
            exported = call("GET", f"/v1/patients/{person['id']}/export", admin)
            reviewed = exported["encounters"][0]["assessments"][0]
            assert reviewed["level"] == "routine"
            assert reviewed["effective_level"] == "priority"
            assert reviewed["override"] == override
            assert "storage_key" not in exported["encounters"][0]["images"][0]
            audited(person["id"], "export")
            print("specialist override and structured export audited")
            fid = result["followup_id"]
            assert post(f"followups/{fid}/complete",doctor,None,200)["status"] == "completed"
            post(f"images/{scan['image_id']}/annotations",doctor,
                 {"coordinates":[[.1,.1],[.1,.3],[.3,.3]],"kind":"uncertain"})
            revisit = post("encounters",screener,{"patient_id":person["id"]})["id"]
            no_site = upload(revisit,screener,png(mode),site=None)
            quality(no_site)
            missing = dispatch("longitudinal-compare",doctor,
                {"baseline_image_id":scan["image_id"],"followup_image_id":no_site["image_id"]},409)
            assert missing["detail"]["code"]=="ANATOMICAL_SITE_REQUIRED"
            print("longitudinal blocked:", missing["detail"]["code"])
            match = upload(revisit,screener,png(mode))
            quality(match)
            comparison = dispatch("longitudinal-compare",doctor,
                {"baseline_image_id":scan["image_id"],"followup_image_id":match["image_id"]})
            assert poll(call,doctor,comparison["task_id"])["result"]["followup_image_id"] == match["image_id"]
    print("three simulated patient workflows passed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8000")
    parser.add_argument("--public-image")
    parser.add_argument("--public-evidence-ref", type=UUID)
    parser.add_argument("--expect-provider",choices=["local_stub","hospital_sim"])
    args = parser.parse_args()
    workflow(HTTP(args.url), public_path=args.public_image, public_evidence=args.public_evidence_ref,
             expected_provider=args.expect_provider)
