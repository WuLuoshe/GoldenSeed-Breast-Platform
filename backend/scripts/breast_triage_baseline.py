"""Retrain the breast triage logistic baseline on a local public cohort.

Cohort format (JSONL, one record per line)::

    {"patient_id": "P0001", "age": 52,
     "risk_factors": {"family_history_breast_cancer": true},
     "lesion": {"shape": "irregular", "margin": "spiculated", "birads": "5"},
     "receptors": {"her2_status": "3+", "ki67_percent": 30},
     "label": "malignant"}

Split policy (important)
-----------------------
CBIS-DDSM and CMMD are *lesion-level* tables: one patient contributes several
rows (CC + MLO views, left and right breast). Splitting rows at random would put
the same lesion in both train and holdout and inflate every metric. Every split
here is therefore **grouped by patient**: ``build_folds`` never places one
patient's rows in two folds.

Metrics
-------
The primary estimate is the pooled out-of-fold (OOF) prediction from grouped
k-fold cross-validation, reported with bootstrap 95% CIs. Also emitted:
per-fold spread, confusion matrix at the Youden threshold,
sensitivity/specificity/PPV/NPV, Brier score and a calibration table.
``--external`` evaluates the final model on a separate cohort (e.g. CMMD) without
retraining, which is how the domain-shift check is reported.

Run from ``backend/``::

    .\\.venv\\Scripts\\python.exe -m scripts.breast_triage_baseline \
        --cohort ..\\datasets-public\\breast_triage_cohort.jsonl \
        --external ..\\datasets-public\\cmmd_cohort.jsonl

Numbers printed here are prototype statistics of this baseline, not clinical
performance claims.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from app.breast_triage import features
from app.breast_triage.baseline import ARTIFACT_PATH

LABEL_INDEX = {"benign": 0, "malignant": 1}
DEFAULT_FOLDS = 5
DEFAULT_SEED = 42
SUSPICIOUS_PROBABILITY_BAND = 0.65


# ---------------------------------------------------------------- cohort loading
def load_cohort(path: Path) -> tuple[list[dict], list[int]]:
    """Read a JSONL cohort, keeping ``patient_id`` so splits can be grouped."""
    return _parse_cohort(path.read_text(encoding="utf-8"))


def _parse_cohort(text: str) -> tuple[list[dict], list[int]]:
    records: list[dict] = []
    labels: list[int] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row["label"] not in LABEL_INDEX:
            raise ValueError(f"Unsupported label: {row['label']}")
        patient_id = row.get("patient_id")
        records.append({
            "patient_id": str(patient_id).strip() if patient_id is not None else None,
            "age": row.get("age"),
            "sex": row.get("sex", "unknown"),
            "risk_factors": row.get("risk_factors", {}),
            "lesion": row.get("lesion", {}),
            "receptors": row.get("receptors", {}),
        })
        labels.append(LABEL_INDEX[row["label"]])
    return records, labels


def group_keys(records: list[dict]) -> tuple[list[str], int]:
    """Return one grouping key per row plus the number of ungrouped rows.

    A row without a patient identifier gets a unique key, so it can never be
    silently merged with another patient's rows.
    """
    keys: list[str] = []
    ungrouped = 0
    for index, record in enumerate(records):
        patient_id = record.get("patient_id")
        if patient_id:
            keys.append(f"patient:{patient_id}")
        else:
            keys.append(f"row:{index}")
            ungrouped += 1
    return keys, ungrouped


# ---------------------------------------------------------------------- splitting
def build_folds(keys: list[str], k: int, seed: int = DEFAULT_SEED) -> list[np.ndarray]:
    """Grouped k-fold split: a group (patient) never spans two folds.

    Groups are shuffled then greedily assigned to the lightest fold, which keeps
    fold sizes comparable even when patients contribute different row counts.
    """
    members: dict[str, list[int]] = defaultdict(list)
    for index, key in enumerate(keys):
        members[key].append(index)
    groups = np.array(list(members), dtype=object)
    rng = np.random.default_rng(seed)
    rng.shuffle(groups)

    loads = [0] * k
    fold_of: dict[str, int] = {}
    for group in groups:
        target = int(np.argmin(loads))
        fold_of[str(group)] = target
        loads[target] += len(members[str(group)])

    folds: list[list[int]] = [[] for _ in range(k)]
    for index, key in enumerate(keys):
        folds[fold_of[key]].append(index)
    return [np.asarray(sorted(fold), dtype=int) for fold in folds]


# ------------------------------------------------------------------------ training
def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -60.0, 60.0)))


def fit(X: np.ndarray, y: np.ndarray, lr: float = 0.1, epochs: int = 5000,
        l2: float = 0.01, tol: float = 1e-8):
    """Full-batch gradient descent with an L2 penalty and a convergence check."""
    n, d = X.shape
    weights = np.zeros(d)
    bias = 0.0
    eps = 1e-12
    previous = None
    loss = float("nan")
    used = 0
    for epoch in range(1, epochs + 1):
        prob = _sigmoid(X @ weights + bias)
        loss = float(
            -np.mean(y * np.log(prob + eps) + (1 - y) * np.log(1 - prob + eps))
            + 0.5 * l2 * float(np.dot(weights, weights))
        )
        error = prob - y
        weights = weights - lr * (X.T @ error / n + l2 * weights)
        bias -= lr * float(error.mean())
        used = epoch
        if previous is not None and abs(previous - loss) < tol:
            break
        previous = loss
    return weights, bias, loss, used


def predict(X: np.ndarray, weights: np.ndarray, bias: float) -> np.ndarray:
    return _sigmoid(X @ weights + bias)


# ------------------------------------------------------------------------- metrics
def rank_auc(prob: np.ndarray, y: np.ndarray) -> float | None:
    """Rank-based AUC (Mann-Whitney) with average ranks for ties; None when a class is absent."""
    prob = np.asarray(prob, dtype=float)
    y = np.asarray(y)
    positives = y == 1
    n_pos = int(positives.sum())
    n_neg = int((~positives).sum())
    if not n_pos or not n_neg:
        return None
    order = np.argsort(prob, kind="mergesort")
    sorted_prob = prob[order]
    ranks = np.empty(len(prob), dtype=float)
    i = 0
    n = len(prob)
    while i < n:
        j = i + 1
        while j < n and sorted_prob[j] == sorted_prob[i]:
            j += 1
        # 1-based positions i+1..j share the average rank
        ranks[order[i:j]] = (i + 1 + j) / 2.0
        i = j
    return float((ranks[positives].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def brier_score(prob: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((prob - y) ** 2))


def confusion(prob: np.ndarray, y: np.ndarray, threshold: float) -> tuple[int, int, int, int]:
    pred = (prob >= threshold).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    return tp, fp, tn, fn


def metrics_at(prob: np.ndarray, y: np.ndarray, threshold: float) -> dict:
    """Sensitivity/specificity/PPV/NPV/accuracy/F1 at one operating threshold."""
    tp, fp, tn, fn = confusion(prob, y, threshold)
    sensitivity = tp / (tp + fn) if tp + fn else None
    specificity = tn / (tn + fp) if tn + fp else None
    ppv = tp / (tp + fp) if tp + fp else None
    npv = tn / (tn + fn) if tn + fn else None
    accuracy = (tp + tn) / len(y) if len(y) else None
    f1 = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    return {
        "threshold": float(threshold),
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "sensitivity": round(sensitivity, 4) if sensitivity is not None else None,
        "specificity": round(specificity, 4) if specificity is not None else None,
        "ppv": round(ppv, 4) if ppv is not None else None,
        "npv": round(npv, 4) if npv is not None else None,
        "accuracy": round(accuracy, 4) if accuracy is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
    }


def youden_threshold(prob: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Threshold maximising sensitivity + specificity - 1 over the raw unique scores."""
    prob = np.asarray(prob, dtype=float)
    y = np.asarray(y)
    candidates = np.unique(prob)
    best_threshold, best_j = 0.5, -1.0
    for threshold in candidates:
        tp, fp, tn, fn = confusion(prob, y, float(threshold))
        if tp + fn == 0 or tn + fp == 0:
            continue
        j = tp / (tp + fn) + tn / (tn + fp) - 1.0
        if j > best_j:
            best_j, best_threshold = j, float(threshold)
    return best_threshold, best_j


def high_sensitivity_threshold(prob: np.ndarray, y: np.ndarray, target: float = 0.95) -> float | None:
    """Highest raw threshold that still reaches the target sensitivity (maximizes specificity)."""
    prob = np.asarray(prob, dtype=float)
    y = np.asarray(y)
    for threshold in reversed(np.unique(prob)):
        tp, fp, tn, fn = confusion(prob, y, float(threshold))
        if tp + fn and tp / (tp + fn) >= target:
            return float(threshold)
    return None


def calibration_table(prob: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    """Observed malignant rate vs mean predicted probability per probability bin."""
    indices = np.minimum(bins - 1, (prob * bins).astype(int))
    table: list[dict] = []
    for index in range(bins):
        lower, upper = index / bins, (index + 1) / bins
        mask = indices == index
        count = int(mask.sum())
        if not count:
            continue
        table.append({
            "bin": f"{lower:.1f}-{upper:.1f}",
            "count": count,
            "mean_predicted": round(float(prob[mask].mean()), 4),
            "observed_rate": round(float(y[mask].mean()), 4),
        })
    return table


def bootstrap_ci(prob: np.ndarray, y: np.ndarray, threshold: float,
                 rounds: int = 1000, seed: int = 7, keys: list[str] | None = None) -> dict:
    """Percentile bootstrap 95% CI for AUC, sensitivity and specificity."""
    rng = np.random.default_rng(seed)
    n = len(y)
    if keys is not None:
        if len(keys) != n:
            raise ValueError("Expected one patient key per row")
        groups = defaultdict(list)
        for i, key in enumerate(keys):
            groups[key].append(i)
        clusters = list(groups.values())
        n = len(clusters)
    samples: dict[str, list[float]] = {"auc": [], "sensitivity": [], "specificity": []}
    for _ in range(rounds):
        index = rng.integers(0, n, n)
        if keys is not None:
            index = np.concatenate([clusters[i] for i in index])
        sample_prob, sample_y = prob[index], y[index]
        if len(np.unique(sample_y)) < 2:
            continue
        auc = rank_auc(sample_prob, sample_y)
        if auc is not None:
            samples["auc"].append(auc)
        stats = metrics_at(sample_prob, sample_y, threshold)
        if stats["sensitivity"] is not None:
            samples["sensitivity"].append(stats["sensitivity"])
        if stats["specificity"] is not None:
            samples["specificity"].append(stats["specificity"])
    result: dict[str, list[float] | None] = {}
    for key, values in samples.items():
        if values:
            result[key] = [round(float(np.percentile(values, 2.5)), 4),
                           round(float(np.percentile(values, 97.5)), 4)]
        else:
            result[key] = None
    return result


def evaluate(prob: np.ndarray, y: np.ndarray, *, keys=None, frozen_thresholds=None) -> dict:
    """Only select operating points when no development thresholds were supplied."""
    if frozen_thresholds is None:
        threshold, _ = youden_threshold(prob, y)
        high = high_sensitivity_threshold(prob, y, 0.95)
    else:
        threshold = frozen_thresholds["youden"]
        high = frozen_thresholds["high_sensitivity"]
    block = {
        "n": int(len(y)),
        "n_malignant": int((y == 1).sum()),
        "n_benign": int((y == 0).sum()),
        "auc": rank_auc(prob, y),
        "brier": round(brier_score(prob, y), 4),
    }
    block["at_youden"] = metrics_at(prob, y, threshold)
    tp, fp, tn, fn = confusion(prob, y, threshold)
    block["youden_j"] = (round(tp / (tp + fn) + tn / (tn + fp) - 1, 4)
                         if tp + fn and tn + fp else None)
    block["at_default_suspicious_0_65"] = metrics_at(prob, y, SUSPICIOUS_PROBABILITY_BAND)

    if high is not None:
        block["at_sensitivity_0_95"] = metrics_at(prob, y, high)

    block["calibration"] = calibration_table(prob, y)
    block["bootstrap_ci_95"] = bootstrap_ci(prob, y, threshold, keys=keys)
    return block


# ------------------------------------------------------------------------ artifact
def _load_template(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "model_name": "breast-triage-lr-baseline",
        "version": "baseline-v1.0.0",
        "feature_names": list(features.FEATURE_NAMES),
        "bias": 0.0,
        "weights": [0.0] * len(features.FEATURE_NAMES),
        "trained_on": "untrained",
        "cohort_note": "",
        "simulated": True,
    }


def _fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _provenance(path: Path | None, digest: str) -> dict:
    """Check supplied declarations against the exact bytes used for training."""
    fields = ("source_type", "dataset_name", "license_or_approval", "sha256", "label_source")
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError) as exc:
        print(f"Invalid provenance manifest: {exc}", file=sys.stderr)
        data = {}
    if not isinstance(data, dict):
        data = {}
    info = {key: data[key].strip() for key in fields if isinstance(data.get(key), str)}
    info["attestation"] = "caller_manifest"
    info["verified"] = (
        all(info.get(key) for key in fields)
        and info["source_type"] in {"public_cohort", "authorized_hospital"}
        and info["sha256"].lower() == digest
    )
    if not info["verified"]:
        print("WARNING: missing, synthetic or invalid provenance (check SHA256 and "
              "required fields). Marking artifact simulated.", file=sys.stderr)
    return info


def cross_validate(X: np.ndarray, y: np.ndarray, keys: list[str], k: int,
                   seed: int = DEFAULT_SEED) -> tuple[np.ndarray, list[dict], dict]:
    """Grouped k-fold CV; returns pooled OOF probabilities and per-fold summaries."""
    folds = build_folds(keys, k, seed)
    oof = np.full(len(y), np.nan)
    per_fold: list[dict] = []
    for index, test_index in enumerate(folds):
        train_index = np.concatenate([folds[j] for j in range(len(folds)) if j != index])
        if np.unique(y[train_index]).size < 2:
            raise SystemExit(f"Single-class training fold {index + 1}: both labels are required.")
        weights, bias, loss, epochs = fit(X[train_index], y[train_index])
        oof[test_index] = predict(X[test_index], weights, bias)
        per_fold.append({
            "fold": index + 1,
            "train": int(len(train_index)),
            "test": int(len(test_index)),
            "auc": rank_auc(oof[test_index], y[test_index]),
            "train_loss": round(float(loss), 6),
            "epochs": int(epochs),
        })
    aucs = [row["auc"] for row in per_fold if row["auc"] is not None]
    summary = {
        "folds": len(folds),
        "auc_mean": round(float(np.mean(aucs)), 4) if aucs else None,
        "auc_sd": round(float(np.std(aucs, ddof=1)), 4) if len(aucs) > 1 else None,
        "auc_min": round(float(np.min(aucs)), 4) if aucs else None,
        "auc_max": round(float(np.max(aucs)), 4) if aucs else None,
    }
    return oof, per_fold, summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Grouped-CV retrain of the triage baseline")
    parser.add_argument("--feature-set", choices=("full", "pre_diagnosis"), default="full")
    parser.add_argument("--cohort", required=True, type=Path)
    parser.add_argument("--external", type=Path, default=None,
                        help="独立外部测试队列（如 CMMD）：只评估，不参与训练")
    parser.add_argument("--provenance-manifest", type=Path)
    parser.add_argument("--allow-ungrouped", action="store_true")
    parser.add_argument("--folds", type=int, default=DEFAULT_FOLDS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--artifact", type=Path, default=ARTIFACT_PATH)
    args = parser.parse_args()

    if not args.cohort.exists():
        raise SystemExit(f"Cohort not found: {args.cohort}")

    cohort_bytes = args.cohort.read_bytes()
    digest = hashlib.sha256(cohort_bytes).hexdigest()
    provenance = _provenance(args.provenance_manifest, digest)
    records, labels = _parse_cohort(cohort_bytes.decode("utf-8"))
    if len(records) < 10:
        raise SystemExit("At least 10 labeled records are required to retrain.")
    y = np.asarray(labels, dtype=float)
    if len(np.unique(y)) < 2:
        raise SystemExit("Cohort must contain both benign and malignant labels.")

    pre = args.feature_set == "pre_diagnosis"
    names = features.PRE_DIAGNOSIS_FEATURE_NAMES if pre else features.FEATURE_NAMES

    def matrix(rows):
        return np.asarray([features.extract_pre_diagnosis(r) if pre else features.encode(r)[0]
                           for r in rows], dtype=float)

    X = matrix(records)
    keys, ungrouped = group_keys(records)
    if provenance["verified"] and ungrouped and not args.allow_ungrouped:
        raise SystemExit("Missing patient_id in training cohort. Use --allow-ungrouped to override.")
    if args.external:
        if not args.external.exists():
            raise SystemExit(f"External cohort not found: {args.external}")
        ext_records, ext_labels = load_cohort(args.external)
        ext_keys, ext_missing = group_keys(ext_records)
        if not ext_keys:
            raise SystemExit("External cohort is empty.")
        if provenance["verified"] and ext_missing and not args.allow_ungrouped:
            raise SystemExit("Missing patient_id in external cohort. Use --allow-ungrouped to override.")
        if any(key.startswith("patient:") for key in set(keys).intersection(ext_keys)):
            raise SystemExit("Training and external cohorts have patient_id overlap.")
        if ungrouped or ext_missing:
            print("WARNING: missing patient_id prevents full overlap checks.", file=sys.stderr)
    n_groups = len(set(keys))
    if n_groups < 2:
        raise SystemExit("Need at least two distinct patients to build grouped folds.")
    k = max(2, min(args.folds, n_groups))

    oof, per_fold, cv_summary = cross_validate(X, y, keys, k, args.seed)
    if np.isnan(oof).any():
        raise SystemExit("Some records were never held out; fold construction failed.")

    oof_metrics = evaluate(oof, y, keys=keys)
    weights, bias, train_loss, epochs = fit(X, y)

    template = _load_template(args.artifact)
    artifact = dict(template)
    artifact["feature_names"] = list(names)
    artifact["feature_set"] = args.feature_set
    artifact["weights"] = [round(float(w), 6) for w in weights]
    artifact["bias"] = round(float(bias), 6)
    artifact.pop("external_validation", None)
    artifact["provenance"] = provenance
    is_non_simulated = bool(provenance["verified"] and ungrouped == 0)
    if provenance["verified"] and ungrouped:
        print("WARNING: ungrouped records present despite provenance manifest; marking artifact simulated.",
              file=sys.stderr)
    name = provenance.get("dataset_name") or args.cohort.name
    if is_non_simulated:
        source_prefix = str(provenance.get("source_type") or "public_cohort").replace("_", "-")
        artifact["trained_on"] = f"{source_prefix}:{name}"
    else:
        artifact["trained_on"] = f"unverified:{name}"
    artifact["simulated"] = not is_non_simulated
    artifact["cohort_fingerprint"] = digest[:16]
    artifact["training"] = {
        "records": len(records),
        "patients": n_groups,
        "ungrouped_records": ungrouped,
        "folds": k,
        "feature_count": int(X.shape[1]),
        "final_fit_loss": round(float(train_loss), 6),
        "final_fit_epochs": int(epochs),
    }
    artifact["holdout_metrics"] = oof_metrics
    artifact["cross_validation"] = {"summary": cv_summary, "per_fold": per_fold}
    artifact["cohort_note"] = (
        f"按患者分组 {k} 折交叉验证重训（{n_groups} 名患者 / {len(records)} 条病灶记录）；"
        "holdout_metrics 为折外预测汇总，阈值由折外预测取 Youden 点，属描述性操作点而非独立验证；"
        "指标仅为原型基线统计，不构成临床性能宣称。"
    )

    if args.external:
        frozen = {
            "youden": float(youden_threshold(oof, y)[0]),
            "high_sensitivity": high_sensitivity_threshold(oof, y, 0.95),
        }
        ext_X = matrix(ext_records)
        ext_y = np.asarray(ext_labels, dtype=float)
        ext_prob = predict(ext_X, weights, bias)
        artifact["external_validation"] = {
            "cohort": args.external.name,
            "fingerprint": _fingerprint(args.external),
            "note": "固定用上述权重直接推理，未参与训练；用于域偏移对照。",
            "frozen_thresholds": frozen,
            "metrics": evaluate(ext_prob, ext_y, keys=ext_keys, frozen_thresholds=frozen),
            "exploratory_external_retuned": evaluate(ext_prob, ext_y, keys=ext_keys),
        }

    args.artifact.parent.mkdir(parents=True, exist_ok=True)
    args.artifact.write_text(json.dumps(artifact, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "artifact": str(args.artifact),
        "records": len(records),
        "patients": n_groups,
        "folds": k,
        "auc_oof": oof_metrics["auc"],
        "auc_ci": oof_metrics["bootstrap_ci_95"]["auc"],
        "youden_threshold": oof_metrics["at_youden"]["threshold"],
        "sensitivity": oof_metrics["at_youden"]["sensitivity"],
        "specificity": oof_metrics["at_youden"]["specificity"],
        "external": bool(args.external),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()