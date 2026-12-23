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
    records: list[dict] = []
    labels: list[int] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row["label"] not in LABEL_INDEX:
            raise ValueError(f"Unsupported label: {row['label']}")
        patient_id = row.get("patient_id") or row.get("case_id")
        records.append({
            "patient_id": str(patient_id) if patient_id else None,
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
    """Rank-based AUC (Mann-Whitney); None when a class is absent."""
    positives = y == 1
    n_pos = int(positives.sum())
    n_neg = int((~positives).sum())
    if not n_pos or not n_neg:
        return None
    order = np.argsort(prob, kind="mergesort")
    ranks = np.empty(len(prob), dtype=float)
    ranks[order] = np.arange(1, len(prob) + 1)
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
        "threshold": round(float(threshold), 4),
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "sensitivity": round(sensitivity, 4) if sensitivity is not None else None,
        "specificity": round(specificity, 4) if specificity is not None else None,
        "ppv": round(ppv, 4) if ppv is not None else None,
        "npv": round(npv, 4) if npv is not None else None,
        "accuracy": round(accuracy, 4) if accuracy is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
    }


def youden_threshold(prob: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Threshold maximising sensitivity + specificity - 1."""
    candidates = np.unique(np.round(prob, 4))
    best_threshold, best_j = 0.5, -1.0
    for threshold in candidates:
        stats = metrics_at(prob, y, float(threshold))
        if stats["sensitivity"] is None or stats["specificity"] is None:
            continue
        j = stats["sensitivity"] + stats["specificity"] - 1
        if j > best_j:
            best_j, best_threshold = j, float(threshold)
    return best_threshold, best_j


def high_sensitivity_threshold(prob: np.ndarray, y: np.ndarray, target: float = 0.95) -> float | None:
    """Lowest threshold that still reaches the target sensitivity."""
    for threshold in np.unique(np.round(prob, 4)):
        stats = metrics_at(prob, y, float(threshold))
        if stats["sensitivity"] is not None and stats["sensitivity"] >= target:
            return float(threshold)
    return None


def calibration_table(prob: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    """Observed malignant rate vs mean predicted probability per probability bin."""
    edges = np.linspace(0.0, 1.0, bins + 1)
    table: list[dict] = []
    for lower, upper in zip(edges[:-1], edges[1:]):
        mask = (prob >= lower) & (prob < upper if upper < 1.0 else prob <= upper)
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
                 rounds: int = 1000, seed: int = 7) -> dict:
    """Percentile bootstrap 95% CI for AUC, sensitivity and specificity."""
    rng = np.random.default_rng(seed)
    n = len(y)
    samples: dict[str, list[float]] = {"auc": [], "sensitivity": [], "specificity": []}
    for _ in range(rounds):
        index = rng.integers(0, n, n)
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


def evaluate(prob: np.ndarray, y: np.ndarray) -> dict:
    """Full metric block for one prediction vector (OOF or external)."""
    threshold, youden_j = youden_threshold(prob, y)
    block = {
        "n": int(len(y)),
        "n_malignant": int((y == 1).sum()),
        "n_benign": int((y == 0).sum()),
        "auc": rank_auc(prob, y),
        "brier": round(brier_score(prob, y), 4),
    }
    block["at_youden"] = metrics_at(prob, y, threshold)
    block["youden_j"] = round(float(youden_j), 4)
    block["at_default_suspicious_0_65"] = metrics_at(prob, y, SUSPICIOUS_PROBABILITY_BAND)

    high = high_sensitivity_threshold(prob, y, 0.95)
    if high is not None:
        block["at_sensitivity_0_95"] = metrics_at(prob, y, high)

    block["calibration"] = calibration_table(prob, y)
    block["bootstrap_ci_95"] = bootstrap_ci(prob, y, threshold)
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


def cross_validate(X: np.ndarray, y: np.ndarray, keys: list[str], k: int,
                   seed: int = DEFAULT_SEED) -> tuple[np.ndarray, list[dict], dict]:
    """Grouped k-fold CV; returns pooled OOF probabilities and per-fold summaries."""
    folds = build_folds(keys, k, seed)
    oof = np.full(len(y), np.nan)
    per_fold: list[dict] = []
    for index, test_index in enumerate(folds):
        train_index = np.concatenate([folds[j] for j in range(len(folds)) if j != index])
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
    parser.add_argument("--cohort", required=True, type=Path)
    parser.add_argument("--external", type=Path, default=None,
                        help="独立外部测试队列（如 CMMD）：只评估，不参与训练")
    parser.add_argument("--folds", type=int, default=DEFAULT_FOLDS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--artifact", type=Path, default=ARTIFACT_PATH)
    args = parser.parse_args()

    if not args.cohort.exists():
        raise SystemExit(f"Cohort not found: {args.cohort}")

    records, labels = load_cohort(args.cohort)
    if len(records) < 10:
        raise SystemExit("At least 10 labeled records are required to retrain.")
    y = np.asarray(labels, dtype=float)
    if len(np.unique(y)) < 2:
        raise SystemExit("Cohort must contain both benign and malignant labels.")

    X = np.asarray([features.encode(record)[0] for record in records], dtype=float)
    keys, ungrouped = group_keys(records)
    n_groups = len(set(keys))
    if n_groups < 2:
        raise SystemExit("Need at least two distinct patients to build grouped folds.")
    k = max(2, min(args.folds, n_groups))

    oof, per_fold, cv_summary = cross_validate(X, y, keys, k, args.seed)
    if np.isnan(oof).any():
        raise SystemExit("Some records were never held out; fold construction failed.")

    oof_metrics = evaluate(oof, y)
    weights, bias, train_loss, epochs = fit(X, y)

    template = _load_template(args.artifact)
    artifact = dict(template)
    artifact["feature_names"] = list(features.FEATURE_NAMES)
    artifact["weights"] = [round(float(w), 6) for w in weights]
    artifact["bias"] = round(float(bias), 6)
    artifact["trained_on"] = f"public-cohort:{args.cohort.name}"
    artifact["simulated"] = False
    artifact["cohort_fingerprint"] = _fingerprint(args.cohort)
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
        if not args.external.exists():
            raise SystemExit(f"External cohort not found: {args.external}")
        ext_records, ext_labels = load_cohort(args.external)
        ext_X = np.asarray([features.encode(r)[0] for r in ext_records], dtype=float)
        ext_y = np.asarray(ext_labels, dtype=float)
        ext_prob = predict(ext_X, weights, bias)
        artifact["external_validation"] = {
            "cohort": args.external.name,
            "fingerprint": _fingerprint(args.external),
            "note": "固定用上述权重直接推理，未参与训练；用于域偏移对照。",
            "metrics": evaluate(ext_prob, ext_y),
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