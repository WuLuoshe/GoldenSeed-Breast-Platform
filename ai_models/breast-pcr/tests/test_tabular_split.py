import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import tabular_baseline as baseline
from datasets import _encode, build_dataset, load_records


def test_preserve_distinct_csv_patient_ids_and_explicit_single_class_train(tmp_path):
    source = tmp_path / "cases.csv"
    source.write_text("patient_id,label,split\n001,1,train\n1,0,test\n", encoding="utf-8")
    _, y, ids, splits, _ = build_dataset(load_records(source))
    assert ids == ["001", "1"]
    assert baseline._split(splits, y, 0, 0.2, patient_ids=ids) == ([0], [], [1])


def test_mixed_patient_can_supply_the_only_negative_without_leaking():
    ids = ["a", "a", *"bcdefghij"]
    y = np.array([0, 1] + [1] * 9)
    tr, va, te = baseline._split([""] * len(y), y, 0, 0.2, patient_ids=ids)
    assert set(y[tr]) == {0, 1} and {0, 1} <= set(tr)
    assert sorted(tr + va + te) == list(range(len(y)))
    assert [len({ids[i] for i in group}) for group in (tr, va, te)] == [6, 2, 2]


def test_one_training_group_requires_both_labels_in_that_group():
    y = np.array([0, 1, 0, 1])
    tr, va, te = baseline._split([""] * 4, y, 0, 0.2, patient_ids=["a", "a", "b", "c"])
    assert tr == [0, 1] and sorted(va + te) == [2, 3]
    with pytest.raises(ValueError):
        baseline._split([""] * 3, y[:3], 0, 0.2, patient_ids=["a", "b", "c"])


def cases():
    records = [
        {"id": f"row{i}", "age": 30 + i, "label": "pCR" if i % 2 else "non_pCR",
         "split": "train" if i < 6 else "val" if i < 8 else "test"}
        for i in range(10)
    ]
    records.insert(2, {"id": "invalid", "pcr_response": "pending", "split": "train"})
    return records


def test_two_runs_in_same_minute_keep_separate_results(tmp_path, monkeypatch):
    from datetime import datetime

    class FixedClock:
        @staticmethod
        def now():
            return datetime(2026, 12, 27, 0, 0)

    source = tmp_path / "cases.json"
    source.write_text(json.dumps(cases()), encoding="utf-8")
    monkeypatch.setattr(baseline, "datetime", FixedClock)
    monkeypatch.setattr(baseline, "RUNS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["baseline", "--data", str(source)])
    baseline.main()
    original, = (tmp_path / "lr").iterdir()
    predictions = (original / "test" / "preds.csv").read_bytes()
    source.write_text(json.dumps([dict(r, id="new_" + r["id"]) for r in cases()]), encoding="utf-8")
    baseline.main()
    assert (original / "test" / "preds.csv").read_bytes() == predictions
    second, = set((tmp_path / "lr").iterdir()) - {original}
    assert b"new_" in (second / "test" / "preds.csv").read_bytes()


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


def test_random_split_keeps_whole_patients():
    records = [{"patient": {"patient_id": i}, "id": f"{i}-{j}",
                "label": "pCR" if i % 2 else "non_pCR"}
               for i in range(20) for j in range(2)]
    _, y, ids, splits, _ = build_dataset(records)
    assert ids[:2] == ["0", "0"]
    parts = baseline._split(splits, y, 2, 0.2, patient_ids=ids)
    assert sorted(sum(parts, [])) == list(range(40))
    assert sum(len({ids[i] for i in part}) for part in parts) == 20
    assert all(set(y[part]) == {0, 1} for part in parts)


@pytest.mark.parametrize("other", ["val", "test"])
def test_explicit_split_rejects_patient_overlap(other):
    records = [{"patient_id": pid, "label": "pCR", "split": split}
               for pid, split in [(" P1 ", "train"), ("P1", other)]]
    _, y, ids, splits, _ = build_dataset(records)
    with pytest.raises(ValueError, match="patient_id overlap"):
        baseline._split(splits, y, 0, 0.2, patient_ids=ids)
