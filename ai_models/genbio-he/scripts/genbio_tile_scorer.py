"""Reusable GPU scoring for the service and full-slide evaluations."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch

import accept_infer as accept
import extract_pathfm_manifest_v2 as pathfm


class TileScorer:
    def __init__(self, encoder_dir, weights, reference_weights=None):
        if not torch.cuda.is_available():
            raise RuntimeError("GenBio-PathFM 原图推理需要 CUDA")
        self.encoder = pathfm.load_encoder(encoder_dir)
        self.groups = [accept.load_models(weights)]
        if reference_weights is not None:
            self.groups.append(accept.load_models(reference_weights))

    def score(self, slide, coords, offset, level, read_px, progress=None):
        return score_windows(self.encoder, self.groups, slide, coords, offset, level, read_px, progress)


def score_windows(encoder, groups, slide, coords, offset, level, read_px, progress=None):
    if not len(coords):
        raise ValueError("没有可评分的读窗")

    def decode(start):
        tiles = [pathfm.read_tile(slide, x + offset, y + offset, level, read_px)
                 for x, y in coords[start:start + pathfm.BATCH]]
        return torch.from_numpy(np.stack(tiles))

    result = []
    next_report = 64
    with ThreadPoolExecutor(max_workers=1) as reader, torch.inference_mode():
        current = reader.submit(decode, 0)
        for start in range(0, len(coords), pathfm.BATCH):
            pixels = current.result()
            if start + pathfm.BATCH < len(coords):
                current = reader.submit(decode, start + pathfm.BATCH)
            batch = pixels.to("cuda", dtype=torch.float16, non_blocking=True)
            # Match the FP16 feature cache before applying heads on the GPU.
            values = encoder(batch).half().float()
            scores = torch.stack([torch.stack([head(values) for head in group]).mean(0)
                                  for group in groups])
            result.append(scores.cpu().numpy())
            done = min(len(coords), start + len(pixels))
            if progress is not None and (done >= next_report or done == len(coords)):
                progress(done)
                next_report = done + 64
    scores = np.concatenate(result, axis=1)
    return scores[0], scores[1] if len(scores) > 1 else None
