"""Exercise the workbench HTTP contract with real cached or raw TIFF slides."""

import argparse
import json
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def request(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    req = Request(url, data=body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def terminal(base, job_id, deadline, require_progress=False):
    last = None
    scored, total = 0, None
    saw_partial = False
    while time.monotonic() < deadline:
        code, job = request(f"{base}/inference/jobs/{job_id}")
        assert code == 200, job
        state = job["status"]
        progress = job.get("progress")
        if require_progress:
            assert progress, job
            done, announced = progress["scored_tiles"], progress["total_tiles"]
            assert done >= scored and (announced is None or done <= announced), progress
            if announced is not None:
                assert total is None or announced == total, progress
                total = announced
            if progress["phase"] == "scoring" and 0 < done < total:
                if not saw_partial:
                    print(f"{job['slide_id']} scoring {done}/{total}", flush=True)
                saw_partial = True
            scored = done
        if state != last:
            print(f"{job['slide_id']} {state}", flush=True)
            last = state
        if state in ("succeeded", "failed"):
            if require_progress and state == "succeeded":
                assert saw_partial and progress["phase"] == "completed" and scored == total, progress
                assert scored == job["result"]["scored_tiles"], job
            return job
        time.sleep(3)
    raise TimeoutError(f"{job_id} 推理未在验收时间内完成")


def check_result(base, version, job, source, low_fp=False):
    assert job["status"] == "succeeded", job
    result = job["result"]
    assert result["source"] == source and result["model_version"] == version, result
    assert result["coordinate_level"] == 0
    assert result["scored_tiles"] > 0
    modes = [("quick", 1, 2), ("expanded", 1, 30)]
    if low_fp:
        assert result["low_fp_calibration_target"] == 1.0
        modes.append(("low_fp", 0, 2))
    for mode, minimum, maximum in modes:
        boxes = result[mode]
        assert minimum <= len(boxes) <= maximum
        assert [box["rank"] for box in boxes] == list(range(1, len(boxes) + 1))
        assert [box["score"] for box in boxes] == sorted((box["score"] for box in boxes), reverse=True)
        for box in boxes:
            assert 0 <= box["x"] < box["x"] + box["width"] <= result["width"], box
            assert 0 <= box["y"] < box["y"] + box["height"] <= result["height"], box
    with urlopen(base + result["heatmap_url"], timeout=10) as response:
        assert response.headers.get_content_type() == "image/jpeg"
        assert response.read(2) == b"\xff\xd8"
    print(f"{job['slide_id']} {result['source']} tiles={result['scored_tiles']} "
          f"quick={len(result['quick'])} expanded={len(result['expanded'])} "
          f"processing={result['seconds']}s"
          + (f" low_fp={len(result['low_fp'])}" if low_fp else ""), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--source", choices=("precomputed", "raw"), default="precomputed")
    parser.add_argument("--low-fp", action="store_true")
    parser.add_argument("--require-progress", action="store_true", help="校验未缓存切片的实际图块进度")
    parser.add_argument("--slides", nargs="+", default=["tumor_044", "normal_111"])
    parser.add_argument("--bad-slide", help="已登记的损坏 TIFF，用来验证任务失败")
    parser.add_argument("--timeout", type=float, default=3600)
    args = parser.parse_args()
    base = args.url.rstrip("/")
    code, health = request(base + "/health")
    assert code == 200 and health["status"] == "ok", health
    assert request(base + "/inference/jobs", {"slide_id": "../unknown"})[0] == 400
    assert request(base + "/inference/jobs", {"slide_id": "unregistered_slide_validation"})[0] == 404
    jobs = []
    for slide in args.slides:
        started = time.monotonic()
        code, job = request(base + "/inference/jobs", {"slide_id": slide})
        milliseconds = (time.monotonic() - started) * 1000
        assert code in (200, 202), job
        if args.source == "precomputed":
            assert code == 200 and milliseconds < 2000, job
        repeated = request(base + "/inference/jobs", {"slide_id": slide})[1]
        assert repeated["job_id"] == job["job_id"]
        print(f"{slide} HTTP {code} {milliseconds:.0f} ms job={job['job_id']}", flush=True)
        jobs.append(job["job_id"])
    deadline = time.monotonic() + args.timeout
    for job_id in jobs:
        job = terminal(base, job_id, deadline, args.require_progress)
        check_result(base, health["model_version"], job, args.source, args.low_fp)
    if args.bad_slide:
        code, bad = request(base + "/inference/jobs", {"slide_id": args.bad_slide})
        assert code == 202 and terminal(base, bad["job_id"], deadline)["status"] == "failed"


if __name__ == "__main__":
    main()
