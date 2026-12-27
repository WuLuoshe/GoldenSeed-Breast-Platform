"""Regression tests for triage, pCR and GenBio numerical boundaries."""
import importlib.util
import io
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, mock_open

import numpy as np
import pytest

from app.breast_triage import baseline, features, rules
from app.breast_triage.cohort_convert import convert_rows
from scripts import breast_triage_baseline as train

ROOT = Path(__file__).resolve().parents[2] / "ai_models"


def load(name, folder="genbio-he/scripts"):
    spec = importlib.util.spec_from_file_location(name, ROOT / folder / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("category", ["0", "4A"])
def test_review_overrides_benign(category):
    record = dict(age=25, risk_factors={"palpable_mobile_lump": True}, receptors={},
                  lesion=dict(shape="oval", margin="circumscribed", calcification="none", birads=category))
    hits = rules.evaluate(record)
    _, prob = baseline.predict(features.encode(record)[0])
    assert prob < .35
    assert rules.decide(prob, hits) == "indeterminate"
    assert rules.decide(.9, hits) == "suspicious"


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf])
def test_invalid_feature(bad):
    with pytest.raises(ValueError, match="finite"):
        baseline.predict([bad] + [0] * (len(features.FEATURE_NAMES) - 1))


@pytest.mark.parametrize("field", ["feature_names", "weights", "bias"])
def test_invalid_artifact(field, tmp_path, monkeypatch):
    data = json.loads(baseline.ARTIFACT_PATH.read_text(encoding="utf8"))
    if field == "feature_names":
        data[field].reverse()
    elif field == "weights":
        data[field][0] = np.inf
    else:
        data[field] = np.nan
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(baseline, "ARTIFACT_PATH", path)
    with pytest.raises(ValueError):
        baseline.load_artifact.__wrapped__()


def test_conflict_quarantines_entire_group():
    rows = [dict(patient_id="P", lesion_id="1", pathology=label)
            for label in ("BENIGN", "BENIGN", "MALIGNANT", "BENIGN")]
    rows.append(dict(patient_id="P", lesion_id="2", pathology="MALIGNANT"))
    for source in (rows, reversed(rows)):
        records, stats = convert_rows(source)
        assert [r["lesion_id"] for r in records] == ["2"]
        assert stats["label_conflict_groups"] == 1
        assert stats["label_conflict_records"] == 4
        assert stats["kept"] == stats["malignant"] == 1
        assert stats["benign"] == stats["duplicate"] == 0


@pytest.mark.parametrize("mode", ["full", "pre_diagnosis"])
def test_train_external_feature_set(mode, tmp_path, monkeypatch):
    artifact = tmp_path / "model.json"
    args = ["train", "--artifact", str(artifact)]
    for flag in ("--cohort", "--external"):
        path = tmp_path / (flag + ".jsonl")
        path.write_text("".join(json.dumps(dict(patient_id=f"{flag}{i}", age=40,
                                                label=label, lesion={"birads": "6"})) + "\n"
                                for i in range(6) for label in ("benign", "malignant")))
        args.extend([flag, str(path)])
    names = features.FEATURE_NAMES
    if mode == "pre_diagnosis":
        args.extend(["--feature-set", mode])
        names = features.PRE_DIAGNOSIS_FEATURE_NAMES
    monkeypatch.setattr(sys, "argv", args)
    extract = Mock(wraps=features.extract_pre_diagnosis)
    monkeypatch.setattr(features, "extract_pre_diagnosis", extract)
    train.main()
    data = json.loads(artifact.read_text(encoding="utf8"))
    assert data["feature_set"] == mode and data["feature_names"] == list(names)
    assert len(data["weights"]) == data["training"]["feature_count"] == len(names)
    assert data["external_validation"]["metrics"]["n"] == 12
    assert extract.call_count == (24 if mode == "pre_diagnosis" else 0)


def test_single_class_fold():
    with pytest.raises(SystemExit, match="Single-class training fold"):
        train.cross_validate(np.zeros((2, 1)), np.array([0, 1]), ["a", "b"], 2)


def test_bin_edges_and_raw_youden(monkeypatch):
    table = train.calibration_table(np.array([.3, .6, .7, 1.]), np.ones(4))
    assert [r["bin"] for r in table] == ["0.3-0.4", "0.6-0.7", "0.7-0.8", "0.9-1.0"]
    monkeypatch.setattr(train, "bootstrap_ci", lambda *a, **kw: {})
    result = train.evaluate(np.array([1., 1., 0., 0., 0., 1.]), np.array([1, 1, 1, 0, 0, 0]),
                            frozen_thresholds={"youden": .5, "high_sensitivity": None})
    assert result["youden_j"] == .3333


@pytest.mark.parametrize("value", ["10-30%", "10% – 30%", "10.5至30%"])
def test_range_pending(value):
    for module in (load("report_compare", "breast-pcr/src"),
                   load("report_compare", "../backend/app/breast_pcr_core")):
        assert module._parse_number(value) is None
        assert module._parse_number("10%") == 10


@pytest.mark.parametrize("raw, expected", [
    ({"ypT": "ypT0", "ypN": "ypNX (0 examined)"}, None),
    ({"ypT": "ypT0", "ypN": "ypNX (0枚)"}, None),
    ({"ypT": "ypT0", "ypN": "ypN0 (10 examined)"}, 1),
    ({"ypT": "ypT0", "ypN": "ypN1mi"}, 0),
    ({"ypT": "ypT0", "ypN": "ypN0(i+)"}, 0),
    ({"mp_grade": 5.9, "ypN": "ypN0"}, None),
    ({"mp_grade": 5}, None), ({"mp_grade": 5, "ypN": "ypNX"}, None),
    ({"mp_grade": 5.0, "ypN": "ypN0"}, 1), ({"mp_grade": 5, "ypN": "ypN+"}, 0),
])
def test_pcr_stage(raw, expected):
    assert load("labels", "breast-pcr/src").resolve_label(raw)[0] == expected


@pytest.fixture
def gen(monkeypatch):
    for name in ("torch", "openslide", "accept_infer", "genbio_quick", "genbio_tile_scorer", "nms_curve"):
        monkeypatch.setitem(sys.modules, name, SimpleNamespace(
            __file__=__file__, GRID=1, pick_quick=Mock(), nms_pick=Mock(),
            T=SimpleNamespace(__file__=__file__, SEEDS=[])))
    for name in ("extract_pathfm_manifest_v2", "genbio_context"):
        monkeypatch.setitem(sys.modules, name, load(name))
    return load("genbio_inference")


def test_sampling(gen):
    slide = SimpleNamespace(properties={"openslide.mpp-x": "1"}, dimensions=(1024, 1024),
                            level_dimensions=[(1024, 1024), (16, 16)])
    assert gen.pathfm.geometry(slide, 0)[:4] == (0, 1., 1., 112)
    for bad in ("500", "0", "nan"):
        slide.properties["openslide.mpp-x"] = bad
        with pytest.raises(ValueError, match="sampling"):
            gen.pathfm.geometry(slide, 0)


def test_froc_replay():
    froc = load("eval_froc_ab")
    slides = [dict(slide="A", rows=[(.50004, 0), (.50003, 0)], lesion_area={}, cover={}, blocks=2)]
    result = froc.evaluate_slides(slides, budgets=[1])
    threshold = result["operating_point_1fp"]["threshold"]
    assert threshold == result["froc_by_budget"][0]["threshold"] == .50004
    assert froc.operating_point(slides, threshold)[1] == 1


@pytest.mark.parametrize("idx, scores", [
    ([[0]], [1]), ([0], [[1]]), ([0, 1], [1]), ([0.0], [1]), ([-1], [1]), ([2], [1]),
    ([0, 0], [1, 2]),
])
def test_invalid_candidates(idx, scores, monkeypatch):
    froc = load("eval_froc_ab")
    monkeypatch.setattr(froc, "open", mock_open(read_data="{}"), raising=False)
    monkeypatch.setattr(froc.os.path, "exists", lambda _: True)
    monkeypatch.setattr(np, "load", Mock(side_effect=[np.zeros((2, 2)), np.array(idx), np.array(scores)]))
    with pytest.raises(ValueError, match="slide A"):
        froc.build_slide("A", 1, ".")


@pytest.mark.parametrize("scale", [[0], [-1], [np.nan], [np.inf], [1, 1], [[1]], 1])
def test_invalid_scale_at_load(gen, tmp_path, scale):
    model = dict(weights_sha256=[], reference_sha256=[], variant="context", columns=[0],
                 release_budget="1", thresholds={"1": .5}, scale=scale)
    with pytest.raises(ValueError, match="scale"):
        gen.Inference(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path,
                      Mock(read_text=Mock(return_value=json.dumps(model))))
    with pytest.raises(ValueError, match="scale"):
        gen.context.model_scores(np.ones((1, 1)), model)


def test_nonfinite_scores(gen, monkeypatch):
    ctx = gen.context
    with pytest.raises(ValueError, match="finite"):
        ctx.model_scores(np.ones((1, 1)), dict(columns=[0], center=[0], scale=[1],
                                               coefficients=[1], intercept=np.inf))
    with pytest.raises(ValueError, match="finite"):
        ctx.top2(np.arange(2), np.array([1., np.nan]))
    monkeypatch.setattr(ctx, "candidate_features", lambda *a: (np.array([0]), None))
    monkeypatch.setattr(ctx, "pick_quick", lambda *a: [0])
    monkeypatch.setattr(ctx, "selection", lambda *a: (np.array([0]), np.array([np.inf])))
    with pytest.raises(ValueError, match="finite"):
        ctx.calibrated_picks(None, None, [1], dict(thresholds={"1": 0}, release_budget="1"))


def test_queue_overflow_and_retry(gen, monkeypatch):
    service = gen.Inference.__new__(gen.Inference)
    service.lock, service.jobs, service.worker = threading.Lock(), {}, Mock()
    service.slide_path = lambda sid: sid
    service.job_id = lambda sid, revision: sid
    service.cached_job = lambda jid: None
    monkeypatch.setattr(gen, "file_revision", lambda path: 1)
    for i in range(gen.MAX_PENDING_JOBS):
        service.submit(str(i))
    service.jobs["0"]["status"] = "running"
    assert service.submit("0")["status"] == "running"
    body = b'{"slide_id":"extra"}'
    request = SimpleNamespace(path="/inference/jobs", headers={"Content-Length": len(body)},
                              rfile=io.BytesIO(body), reply=Mock())
    gen.handler_for(service).do_POST(request)
    assert request.reply.call_args.args[0] == 429
    assert service.worker.submit.call_count == gen.MAX_PENDING_JOBS
    service.jobs["0"]["status"] = "failed"
    assert service.submit("extra")["status"] == "queued"


def test_atomic_cleanup(gen, tmp_path, monkeypatch):
    path = tmp_path / "result.json"
    gen.write_json(path, {"old": True})
    seen = []
    original = Path.write_text

    def fail(temp, *args, **kwargs):
        seen.append(temp)
        original(temp, "partial")
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", fail)
    for _ in range(2):
        with pytest.raises(OSError, match="disk full"):
            gen.write_json(path, {})
    assert len(set(seen)) == 2
    assert list(tmp_path.iterdir()) == [path]
    assert json.loads(path.read_text()) == {"old": True}
