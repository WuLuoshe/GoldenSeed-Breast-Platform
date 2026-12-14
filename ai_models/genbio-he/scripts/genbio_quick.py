"""Combine A's leading window with a nearby-duplicate-suppressed increment prediction."""

import numpy as np

GRID = 512


def pick_quick(coords, incremental, reference=None):
    if reference is None or len(incremental) < 2:
        return np.argsort(-incremental)[:2]
    first = int(np.argmax(reference))
    cells = coords // GRID
    separated = np.max(np.abs(cells - cells[first]), axis=1) > 1
    if not separated.any():
        separated[:] = True
        separated[first] = False
    remaining = np.flatnonzero(separated)
    second = int(remaining[np.argmax(incremental[remaining])])
    picks = np.array([first, second])
    return picks[np.argsort(-incremental[picks], kind="stable")]
