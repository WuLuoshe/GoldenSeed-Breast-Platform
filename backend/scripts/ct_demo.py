"""Run the synthetic CT acceptance flow on a local backend and save viewer inputs."""
import argparse
import hashlib
import io
import json
from pathlib import Path
from uuid import uuid4

import numpy as np

from scripts.ct_sample import synthetic_archive
from scripts.configure import staff_environment, staff_passwords
from scripts.demo import HTTP

def run(call, archive_path, output):
    archive = archive_path.read_bytes()
    if archive != synthetic_archive():
        raise ValueError("Use the archive generated locally by scripts.ct_sample")
    passwords = staff_passwords(staff_environment(), ("screener", "clinician", "admin"))

    def token(username):
        return call("POST", "/v1/auth/token",
                    body={"username": username, "password": passwords[username]})["access_token"]

    screener, doctor, admin = (token(role) for role in ("screener", "clinician", "admin"))
    patient = call("POST", "/v1/patients", screener, {"age": 40, "sex": "unknown"}, status=201)
    visit = call("POST", "/v1/encounters", screener, {"patient_id": patient["id"]}, status=201)
    evidence = call("POST", f"/v1/patients/{patient['id']}/image-consents", screener,
                    {"evidence_ref": str(uuid4())}, status=201)
    study = call("POST", f"/v1/encounters/{visit['id']}/ct-studies?consent_id={evidence['id']}",
                 doctor, archive, {"Content-Type": "application/zip"}, status=201)
    root = f"/v1/ct-studies/{study['id']}"
    geometry = call("GET", root, doctor)["geometry"]
    volume = call("GET", root + "/volume", doctor)
    assert np.load(io.BytesIO(volume), allow_pickle=False).shape == (3, 24, 32)
    output.mkdir(parents=True, exist_ok=True)
    (output / "volume.npy").write_bytes(volume)
    (output / "geometry.json").write_text(json.dumps(geometry, indent=2), encoding="utf-8")
    for plane in ("axial", "coronal", "sagittal"):
        png = call("GET", root + f"/slices/{plane}?index=1", doctor)
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        (output / f"{plane}.png").write_bytes(png)
    marker = call("POST", root + "/markers", doctor,
                  {"label_code": "DEMO_POINT", "space": "voxel_xyz", "position": [2, 3, 1]}, status=201)
    assert np.allclose(marker["lps_mm"], [7.6, 21.0, 32.0])
    preview_marker = {key: marker[key] for key in ("label_code", "voxel_xyz", "lps_mm")}
    (output / "marker.json").write_text(json.dumps(preview_marker, indent=2), encoding="utf-8")
    events = call("GET", f"/v1/audit?target_id={study['id']}", admin)
    assert {"ct_reconstructed", "view_image", "ct_marker_created"} <= {event["action"] for event in events}
    print(f"Synthetic CT SHA-256: {hashlib.sha256(archive).hexdigest()}")
    print(f"Grid (z,y,x): {geometry['shape_zyx']}; voxel [2, 3, 1] -> LPS {marker['lps_mm']} mm")
    print("Three views, calibrated volume, spatial marker and audit verified.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path("runtime/ct-synthetic.zip"))
    parser.add_argument("--output", type=Path, default=Path("runtime/ct-preview"))
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    run(HTTP(args.url), args.archive, args.output)

if __name__ == "__main__":
    main()
