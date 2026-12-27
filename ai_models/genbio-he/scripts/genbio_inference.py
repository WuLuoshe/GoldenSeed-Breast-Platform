"""Local GenBio-PathFM inference for the pathology workbench."""

import argparse
import hashlib
import json
import logging
import re
import tempfile
import threading
from contextlib import contextmanager
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import openslide

import accept_infer as accept
import extract_pathfm_manifest_v2 as pathfm
import genbio_context as context
import genbio_quick as quick
import genbio_tile_scorer as tiles

MAX_PENDING_JOBS = 16


class QueueFullError(RuntimeError):
    pass


ROOT = Path(__file__).resolve().parent.parent
FEATURES = ROOT / "数据" / "features"
SLIDES = ROOT / "数据" / "CAMELYON16" / "images"
WEIGHTS = FEATURES / "genbio_final" / "models"
ENCODER = ROOT / "models" / "genbio-pathfm"
DEMO_SLIDES = ("tumor_044", "normal_111")
SLIDE_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
KEY = re.compile(r"[a-f0-9]{64}")
LOG = logging.getLogger(__name__)


def digest(path, algorithm="sha256"):
    with path.open("rb") as source:
        return hashlib.file_digest(source, algorithm).hexdigest()


@contextmanager
def atomic_output(path):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".tmp",
                                     delete=False) as handle:
        temp = Path(handle.name)
    try:
        yield temp
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, value):
    with atomic_output(path) as temp:
        temp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def file_revision(path):
    info = path.stat()
    return (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)


def tissue_coordinates(slide, thumb, read_l0, offset):
    width, height = slide.dimensions
    pixels = np.asarray(thumb, dtype=np.int16)
    # The thumbnail removes white background before full-resolution reads.
    tissue = (pixels.max(axis=2) - pixels.min(axis=2) >= 12) & (pixels.min(axis=2) < 235)
    mask = np.pad(tissue.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    xs = np.arange(0, width, pathfm.BOX)
    ys = np.arange(0, height, pathfm.BOX)
    sx, sy = thumb.width / width, thumb.height / height
    left = np.floor(xs * sx).astype(int)
    top = np.floor(ys * sy).astype(int)
    right = np.minimum(thumb.width, np.ceil((xs + pathfm.BOX) * sx).astype(int))
    bottom = np.minimum(thumb.height, np.ceil((ys + pathfm.BOX) * sy).astype(int))
    counts = (mask[np.ix_(bottom, right)] - mask[np.ix_(top, right)]
              - mask[np.ix_(bottom, left)] + mask[np.ix_(top, left)])
    area = np.outer(bottom - top, right - left)
    row, column = np.where((area > 0) & (counts >= 0.10 * area))
    coords = np.column_stack((xs[column], ys[row]))
    valid, _, _ = pathfm.validity(coords, read_l0, offset, width, height)
    return coords[valid]


class Inference:
    def __init__(self, slides_dir, cache_dir, weights_dir, encoder_dir, quick_reference_weights=None,
                 confidence_model_path=None):
        self.slides_dir = slides_dir.resolve(strict=True)
        self.cache = cache_dir.resolve()
        self.cache.mkdir(parents=True, exist_ok=True)
        self.weights = weights_dir
        self.encoder = encoder_dir
        self.quick_reference_weights = quick_reference_weights
        self.confidence = None
        self._scorer = None
        components = [Path(__file__), Path(pathfm.__file__), Path(accept.__file__),
                      Path(accept.T.__file__), Path(quick.__file__), Path(tiles.__file__),
                      encoder_dir / "config.json",
                      encoder_dir / "configuration_genbio_pathfm.py",
                      encoder_dir / "modeling_genbio_pathfm.py", encoder_dir / "model.safetensors"]
        heads = [weights_dir / f"s{seed}.pt" for seed in accept.T.SEEDS]
        components += heads
        if quick_reference_weights is not None:
            references = [quick_reference_weights / f"s{seed}.pt" for seed in accept.T.SEEDS]
            components += references
        if confidence_model_path is not None:
            if quick_reference_weights is None:
                raise ValueError("低误报入口需要快筛参考分类头")
            confidence = json.loads(confidence_model_path.read_text(encoding="utf-8"))
            if (confidence["weights_sha256"] != [digest(p) for p in heads]
                    or confidence["reference_sha256"] != [digest(p) for p in references]):
                raise ValueError("置信度校准文件与当前权重不一致")
            cutoff = confidence["thresholds"][confidence["release_budget"]]
            if cutoff is None or not np.isfinite(cutoff):
                raise ValueError("置信度阈值不可用")
            if (confidence["variant"] in context.FEATURE_SETS
                    or confidence["variant"] == "first_hint_agreement" or "scale" in confidence):
                context.validate_scale(confidence)
            self.confidence = confidence
            components += [confidence_model_path, Path(context.__file__)]
        self.version = hashlib.sha256("".join(digest(p) for p in components).encode()).hexdigest()
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.lock = threading.Lock()
        self.jobs = {}

    def slide_path(self, slide_id):
        if not isinstance(slide_id, str) or not SLIDE_ID.fullmatch(slide_id):
            raise ValueError("slide_id 必须为已登记的切片编号")
        path = (self.slides_dir / f"{slide_id}.tif").resolve()
        if path.parent != self.slides_dir or not path.is_file():
            raise FileNotFoundError("切片未登记")
        return path

    def job_id(self, slide_id, revision):
        payload = json.dumps((self.version, slide_id, revision)).encode()
        return hashlib.sha256(payload).hexdigest()

    def cached_job(self, job_id):
        path = self.cache / f"{job_id}.json"
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
            heatmap = job["result"]["heatmap_url"].removeprefix("/inference/heatmaps/")
            if (job["status"] == "succeeded" and KEY.fullmatch(heatmap.removesuffix(".jpg"))
                    and heatmap.endswith(".jpg") and (self.cache / heatmap).stat().st_size > 0):
                return job
        except (OSError, KeyError, TypeError, AttributeError, ValueError):
            pass
        return None

    def submit(self, slide_id):
        path = self.slide_path(slide_id)
        revision = file_revision(path)
        job_id = self.job_id(slide_id, revision)
        with self.lock:
            cached = self.cached_job(job_id)
            if cached is not None:
                return cached
            current = self.jobs.get(job_id)
            if current and current["status"] != "failed":
                return current.copy()
            if sum(job["status"] in {"queued", "running"} for job in self.jobs.values()) >= MAX_PENDING_JOBS:
                raise QueueFullError("推理队列已满，请稍后重试")
            pending = {"job_id": job_id, "slide_id": slide_id, "status": "queued",
                       "progress": {"phase": "queued", "scored_tiles": 0, "total_tiles": None}}
            self.jobs[job_id] = pending
            try:
                self.worker.submit(self.run, pending, path, revision)
            except RuntimeError:
                self.jobs.pop(job_id)
                raise
            return pending.copy()

    def status(self, job_id):
        with self.lock:
            return self.cached_job(job_id) or self.jobs.get(job_id, {}).copy()

    def run(self, job, path, revision):
        job_id = job["job_id"]

        def report(phase, done=0, total=None):
            with self.lock:
                self.jobs[job_id] = dict(job, status="running",
                                         progress={"phase": phase, "scored_tiles": done, "total_tiles": total})

        report("preparing")
        try:
            result = self.result(path, revision, progress=report)
            with self.lock:
                write_json(self.cache / f"{job_id}.json", dict(job, status="succeeded", result=result,
                           progress={"phase": "completed", "scored_tiles": result["scored_tiles"],
                                     "total_tiles": result["scored_tiles"]}))
                self.jobs.pop(job_id)
        except (openslide.OpenSlideError, OSError, ValueError, RuntimeError) as exc:
            LOG.exception("Inference failed for %s", job["slide_id"])
            if isinstance(exc, openslide.OpenSlideError):
                error = "无法读取全切片 TIFF，文件可能损坏或格式不受支持"
            elif isinstance(exc, ValueError):
                error = str(exc)
            else:
                error = "推理失败，请检查切片文件和模型运行环境"
            with self.lock:
                self.jobs[job_id] = dict(self.jobs[job_id], status="failed", error=error)
        except Exception:
            LOG.exception("Unexpected inference failure for %s", job["slide_id"])
            with self.lock:
                self.jobs[job_id] = dict(self.jobs[job_id], status="failed", error="推理任务执行失败")

    def result(self, path, revision, demo_scores=None, progress=None):
        if file_revision(path) != revision:
            raise ValueError("切片文件已更新，请重新提交")
        started = time.monotonic()
        key = hashlib.sha256((self.version + digest(path)).encode()).hexdigest()
        artifact = self.cache / f"{key}.result.json"
        heat = self.cache / f"{key}.jpg"
        if artifact.is_file() and heat.is_file() and heat.stat().st_size > 0:
            if file_revision(path) != revision:
                raise ValueError("切片文件已更新，请重新提交")
            return json.loads(artifact.read_text(encoding="utf-8"))
        with openslide.OpenSlide(str(path)) as slide:
            try:
                mpp = [float(slide.properties[f"openslide.mpp-{axis}"]) for axis in "xy"]
            except (KeyError, ValueError) as exc:
                raise ValueError("切片缺少有效的像素间距（MPP）") from exc
            if not all(np.isfinite(value) and value > 0 for value in mpp):
                raise ValueError("切片缺少有效的像素间距（MPP）")
            size = slide.dimensions
            thumb = slide.get_thumbnail((accept.MAX_SIDE, accept.MAX_SIDE)).convert("RGB")
            if demo_scores is None:
                level, _, _, read_px, read_l0, offset = pathfm.geometry(slide, 0)
                meta = {"read_l0": read_l0, "offset_l0": offset}
                coords = tissue_coordinates(slide, thumb, read_l0, offset)
                if not len(coords):
                    raise ValueError("切片没有可推理的组织图块")
                report_tiles = None
                if progress is not None:
                    progress("scoring", 0, len(coords))

                    def report_tiles(done):
                        progress("scoring", done, len(coords))

                logits, reference = self.score(slide, coords, offset, level, read_px, report_tiles)
            else:
                coords, logits, reference, meta = demo_scores
        if file_revision(path) != revision:
            raise ValueError("切片文件已更新，请重新提交")
        if not len(coords) or len(coords) != len(logits) or not np.isfinite(logits).all():
            raise ValueError("图块坐标或模型分数不可用")
        if reference is not None and (len(reference) != len(logits) or not np.isfinite(reference).all()):
            raise ValueError("快筛参考分数不可用")
        if progress is not None:
            progress("rendering", len(coords), len(coords))
        heatmap = accept.render_heatmap(thumb, size, meta, coords, np.arange(len(coords)), logits)
        with atomic_output(heat) as heat_tmp:
            heatmap.save(heat_tmp, format="JPEG", quality=88)
        side = int(meta["read_l0"])
        offset = int(meta["offset_l0"])

        def boxes(picks, values=None):
            return [{"rank": rank, "x": int(coords[i, 0]) + offset, "y": int(coords[i, 1]) + offset,
                     "width": side, "height": side,
                     "score": float(logits[i] if values is None else values[rank - 1])}
                    for rank, i in enumerate(picks, start=1)]

        result = {"model_version": self.version, "heatmap_url": f"/inference/heatmaps/{key}.jpg",
                  "width": size[0], "height": size[1], "coordinate_level": 0,
                  "scored_tiles": len(coords), "seconds": round(time.monotonic() - started, 2),
                  "source": "precomputed" if demo_scores is not None else "raw",
                  "quick": boxes(quick.pick_quick(coords, logits, reference)),
                  "expanded": boxes(accept.nms_pick(coords, logits, r=3, k=30))}
        if self.confidence is not None:
            picks, scores = context.calibrated_picks(coords, logits, reference, self.confidence)
            result["low_fp"] = boxes(picks, scores)
            result["low_fp_calibration_target"] = float(self.confidence["release_budget"])
        write_json(artifact, result)
        return result

    def score(self, slide, coords, offset, level, read_px, progress=None):
        if self._scorer is None:
            self._scorer = tiles.TileScorer(self.encoder, self.weights, self.quick_reference_weights)
        return self._scorer.score(slide, coords, offset, level, read_px, progress)

    def prewarm(self):
        if self.encoder.resolve() != ENCODER.resolve():
            raise ValueError("演示样片特征来自默认 PathFM 编码器，请通过原图推理预计算")
        pending = []
        for sid in DEMO_SLIDES:
            path = self.slide_path(sid)
            revision = file_revision(path)
            job_id = self.job_id(sid, revision)
            cached = self.cached_job(job_id)
            if cached is not None and cached["result"].get("source") == "precomputed":
                print(f"{sid} cache ready as {job_id}", flush=True)
            else:
                pending.append((sid, path, revision, job_id))
        if not pending:
            return
        heads = accept.load_models(self.weights, device="cpu")
        reference_heads = (accept.load_models(self.quick_reference_weights, device="cpu")
                           if self.quick_reference_weights is not None else None)
        sums = ROOT / "数据" / "CAMELYON16" / "checksums.md5"
        checksums = {}
        for line in sums.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2:
                checksums[parts[1].lstrip("*").replace("\\", "/")] = parts[0]
        for sid, path, revision, job_id in pending:
            if digest(path, "md5") != checksums.get(f"images/{path.name}"):
                raise ValueError(f"{sid} 与预计算分数所用的 CAMELYON16 原图不一致")
            features = np.load(Path(pathfm.OUT) / f"{sid}_pathfm.npy", mmap_mode="r")
            valid = np.load(Path(pathfm.OUT) / f"{sid}_valid.npy")
            indices, scores = accept.score_features(heads, features, valid, device="cpu")
            logits = scores.mean(axis=0)
            reference = None
            if reference_heads is not None:
                _, reference_scores = accept.score_features(reference_heads, features, valid, device="cpu")
                reference = reference_scores.mean(axis=0)
            coords = np.load(Path(pathfm.FEAT) / "coords" / f"{sid}.npy")[indices]
            meta = json.loads((Path(pathfm.OUT) / f"{sid}_meta.json").read_text(encoding="utf-8"))
            result = self.result(path, revision, (coords, logits, reference, meta))
            write_json(self.cache / f"{job_id}.json",
                       {"job_id": job_id, "slide_id": sid, "status": "succeeded", "result": result})
            print(f"{sid} cached as {job_id}", flush=True)


def handler_for(service):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, media="application/json; charset=utf-8"):
            raw = json.dumps(body, ensure_ascii=False).encode() if not isinstance(body, bytes) else body
            self.send_response(status)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            if urlsplit(self.path).path != "/inference/jobs":
                return self.reply(404, {"error": "接口不存在"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("请求需要 JSON body")
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError("请求需要 JSON 对象")
                job = service.submit(body.get("slide_id"))
            except QueueFullError as exc:
                return self.reply(429, {"error": str(exc)})
            except (json.JSONDecodeError, UnicodeError):
                return self.reply(400, {"error": "请求需要合法的 JSON"})
            except ValueError as exc:
                return self.reply(400, {"error": str(exc)})
            except FileNotFoundError as exc:
                return self.reply(404, {"error": str(exc)})
            return self.reply(200 if job["status"] == "succeeded" else 202, job)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/health":
                return self.reply(200, {"status": "ok", "model_version": service.version})
            parent, _, name = path.rpartition("/")
            if parent == "/inference/jobs" and KEY.fullmatch(name):
                job = service.status(name)
                if job:
                    return self.reply(200, job)
            if parent == "/inference/heatmaps" and name.endswith(".jpg") and KEY.fullmatch(name[:-4]):
                heat = service.cache / name
                if heat.is_file():
                    return self.reply(200, heat.read_bytes(), "image/jpeg")
            return self.reply(404, {"error": "任务或结果不存在"})

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--slides-dir", type=Path, default=SLIDES)
    parser.add_argument("--cache-dir", type=Path, default=FEATURES / "genbio_competition")
    parser.add_argument("--weights-dir", type=Path, default=WEIGHTS)
    parser.add_argument("--encoder-dir", type=Path, default=ENCODER)
    parser.add_argument("--quick-reference-weights", type=Path)
    parser.add_argument("--confidence-model", type=Path)
    parser.add_argument("--precompute-demo", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    service = Inference(args.slides_dir, args.cache_dir, args.weights_dir, args.encoder_dir,
                        args.quick_reference_weights, args.confidence_model)
    try:
        if args.precompute_demo:
            service.prewarm()
        else:
            with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(service)) as server:
                print(f"GenBio ready at http://127.0.0.1:{args.port}", flush=True)
                server.serve_forever()
    finally:
        service.worker.shutdown(wait=True, cancel_futures=True)


if __name__ == "__main__":
    main()
