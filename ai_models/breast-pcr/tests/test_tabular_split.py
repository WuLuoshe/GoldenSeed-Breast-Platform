import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import tabular_baseline as baseline
from datasets import _encode, build_dataset


def cases():
    records = [
        {"id": f"row{i}", "age": 30 + i, "label": "pCR" if i % 2 else "non_pCR",
         "split": "train" if i < 6 else "val" if i < 8 else "test"}
        for i in range(10)
    ]
    records.insert(2, {"id": "invalid", "pcr_response": "pending", "split": "train"})
    return records


def test_invalid_row_does_not_shift_explicit_splits(tmp_path, monkeypatch):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases()), encoding="utf-8")
    monkeypatch.setattr(baseline, "RUNS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["baseline", "--data", str(path)])
    baseline.main()
    run, = (tmp_path / "lr").iterdir()
    for part, folder, expected in (("val", run, ["row6", "row7"]),
                                   ("test", run / "test", ["row8", "row9"])):
        config = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
        assert config["split"] == part
        assert (config["n_train"], config["n_val"], config["n_test"]) == (6, 2, 2)
        with (folder / "preds.csv").open(encoding="utf-8") as stream:
            assert [r["id"] for r in csv.DictReader(stream)] == expected


def test_only_training_rows_determine_preprocessing():
    df, y, ids, splits, dropped = build_dataset(cases())
    assert len(df) == len(y) == len(ids) == len(splits) == 10
    assert [item["patient_id"] for item in dropped] == ["invalid"]
    tr, va, te = baseline._split(splits, y, 0, 0.2)
    df.loc[tr[0], "age"] = np.nan
    df.loc[tr, "grade"] = "seen"
    df.loc[va + te, "grade"] = "unseen"
    df.loc[va + te, "age"] = 95
    X, names = _encode(df, tr)
    assert "grade:unseen" not in names
    assert not X[va + te, names.index("grade:seen")].any()
    age = X[:, names.index("age")]
    assert age[tr[0]] == pytest.approx(0)  # 训练集非缺失年龄 31..35 的中位数为 33
    assert age[tr].mean() == pytest.approx(0)
    assert age[tr].std() == pytest.approx(1)
    assert age[va[0]] == pytest.approx((95 - 33) / np.std([33, 31, 32, 33, 34, 35]))


@pytest.mark.parametrize("labels", [[0, 1] * 10, [0] * 9 + [1]])
def test_random_splits_are_disjoint_and_reproducible(labels):
    y = np.array(labels)
    result = baseline._split([""] * len(y), y, 2, 0.2)
    assert result == baseline._split([""] * len(y), y, 2, 0.2)
    tr, va, te = result
    assert sorted(tr + va + te) == list(range(len(y)))
    assert va and te and set(y[tr]) == {0, 1}
    if sum(labels) > 1:
        assert set(y[va]) == set(y[te]) == {0, 1}
    else:
        assert baseline.compute_metrics(y[te], np.zeros(len(te)))[0]["auroc"] is None
