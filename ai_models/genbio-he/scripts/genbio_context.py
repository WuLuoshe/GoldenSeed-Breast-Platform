"""Slide-local features and portable confidence scoring for GenBio candidates."""

import numpy as np

from genbio_quick import GRID, pick_quick
from nms_curve import nms_pick


FEATURE_NAMES = (
    "primary", "primary_iqr", "reference", "reference_iqr",
    "local_max", "local_mean", "local_high_fraction", "local_count", "gap_to_peak",
)
FEATURE_SETS = {
    "context": tuple(range(len(FEATURE_NAMES))),
    "relative_context": (1, 3, 4, 5, 6, 7, 8),
}


def normalized(logits):
    q25, mid, q75 = np.quantile(logits, (.25, .5, .75))
    return np.clip((logits - mid) / max(float(q75 - q25), 0.25), -20.0, 40.0)


def candidate_features(coords, logits, reference):
    indices = np.asarray(nms_pick(coords, logits, r=3, k=100), dtype=np.int64)
    quick = pick_quick(coords, logits, reference)
    indices = np.unique(np.concatenate((indices, quick)))
    z = normalized(logits)
    za = normalized(reference)
    cells = coords // GRID
    by_cell = {}
    for cell, value in zip(map(tuple, cells), z):
        by_cell[cell] = max(by_cell.get(cell, -np.inf), value)
    local = []
    for idx in indices:
        x, y = cells[idx]
        nearby = [by_cell[(x + dx, y + dy)] for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                  if (dx or dy) and (x + dx, y + dy) in by_cell]
        if nearby:
            local.append((max(nearby), np.mean(nearby), np.mean(np.asarray(nearby) > 2), len(nearby)))
        else:
            local.append((0., 0., 0., 0.))
    matrix = np.column_stack((logits[indices], z[indices], reference[indices], za[indices],
                              np.asarray(local).reshape(-1, 4), z[indices] - z.max()))
    return indices, matrix


def validate_scale(model):
    scale = np.asarray(model.get("scale"), dtype=float)
    if (scale.shape != (len(model["columns"]),) or not np.isfinite(scale).all()
            or np.any(scale <= 0)):
        raise ValueError("Calibration scale must have one finite positive value per column")
    return scale


def model_scores(features, model):
    scale = validate_scale(model)
    values = features[:, model["columns"]]
    scores = ((values - np.asarray(model["center"])) / scale
              @ np.asarray(model["coefficients"])) + float(model["intercept"])
    if scores.shape != (len(features),) or not np.isfinite(scores).all():
        raise ValueError("Expected one finite calibration score per candidate")
    return scores


def top2(indices, scores):
    if not np.isfinite(scores).all():
        raise ValueError("Cannot rank non-finite scores")
    order = np.argsort(-scores, kind="stable")[:2]
    return indices[order], scores[order]


def first_hint_features(ranked_features):
    raw_primary, primary, raw_reference, reference = ranked_features[:, :4].T
    return np.column_stack(((primary + reference) / 2, np.abs(primary - reference),
                            np.minimum(raw_primary, raw_reference), np.arange(len(primary))))


def selection(features, quick, a_peak, model):
    variant = model["variant"] if model is not None else "fusion_iqr"
    if variant in FEATURE_SETS:
        return top2(np.arange(len(features)), model_scores(features, model))
    values = features[quick, 1].copy()
    if variant in ("fusion_agreement", "first_hint_agreement"):
        values = (values + features[quick, 3]) / 2
    elif variant == "fusion_source":
        mask = quick == a_peak
        values[mask] = features[quick[mask], 3]
    elif variant != "fusion_iqr":
        raise ValueError(f"未知快筛置信度模型 {variant}")
    positions, confidence = top2(quick, values)
    if variant == "first_hint_agreement":
        return top2(positions, model_scores(first_hint_features(features[positions]), model))
    return positions, confidence


def calibrated_picks(coords, logits, reference, model):
    index, features = candidate_features(coords, logits, reference)
    quick = np.searchsorted(index, pick_quick(coords, logits, reference))
    positions, values = selection(features, quick, np.searchsorted(index, np.argmax(reference)), model)
    threshold = model["thresholds"][model["release_budget"]]
    if not np.isfinite(values).all() or not np.isfinite(threshold):
        raise ValueError("Non-finite calibration values or threshold")
    eligible = values >= threshold
    return index[positions[eligible]], values[eligible]
