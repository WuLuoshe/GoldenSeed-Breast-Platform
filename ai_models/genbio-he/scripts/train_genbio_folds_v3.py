"""GenBio 四折 v3：A/B 两组对照，保存未饱和的排序分数。

组的定义：
- A：整张片没有强阳图块时才补弱阳（片级规则，标签取 _genbio_label.npy）。
- B：对每个小于 0.5 平方毫米且没有强阳窗口的病灶，取重叠最多至多 3 个图块补弱阳
  （病灶级规则，标签取 _genbio_labelB.npy）。

两组共用四折、种子、网格、后处理与选轮次协议。排序分数保存 logit，避免 sigmoid 饱和到 1.0
导致同一分数候选之间的比较失真。
"""
import argparse
import csv
import json
import os
import time

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import roc_auc_score, average_precision_score, balanced_accuracy_score

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTD = os.path.join(ROOT, "数据", "features", "pathfm_dev")
CSV_PATH = os.path.join(ROOT, "张斌_HE模型启动", "名单_v9_40张.csv")

DIM = 4608
HID = 512
MAX_EPOCH = 20
MIN_EPOCH = 6
PATIENCE = 4
N_POS = 400
N_NEG = 1200
BATCH = 512
SCORE_BATCH = 8192
DENSE_POS = 200
SEEDS = [0, 1, 2]
DEV = "cuda" if torch.cuda.is_available() else "cpu"


def read_rows():
    with open(CSV_PATH, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f) if r["use"] == "dev"]


def load_parts(sid, suffix, directory=OUTD):
    x = np.load(os.path.join(directory, sid + "_pathfm.npy"), mmap_mode="r")
    ok = np.load(os.path.join(directory, sid + "_valid.npy"))
    lp = os.path.join(directory, sid + "_genbio_label" + suffix + ".npy")
    wp = os.path.join(directory, sid + "_genbio_weight" + suffix + ".npy")
    if os.path.exists(lp) and os.path.exists(wp):
        lab = np.load(lp)
        w = np.load(wp).astype(np.float32)
    else:
        lab = np.where(ok, 0, -1).astype(np.int8)
        w = ok.astype(np.float32)
    return x, ok, lab, w


def build_pool(sids, seed, suffix, feature_dirs=None):
    rng = np.random.default_rng(seed)
    xs, ys, ws = [], [], []
    for s in sids:
        directory = feature_dirs.get(s, OUTD) if feature_dirs else OUTD
        x, ok, lab, w = load_parts(s, suffix, directory)
        pos = np.where(ok & (lab == 1))[0]
        neg = np.where(ok & (lab == 0))[0]
        pick = []
        if len(pos):
            pick.append(pos if len(pos) <= N_POS else rng.choice(pos, N_POS, replace=False))
        if len(neg):
            pick.append(neg if len(neg) <= N_NEG else rng.choice(neg, N_NEG, replace=False))
        if not pick:
            continue
        idx = np.sort(np.concatenate(pick))
        xs.append(np.array(x[idx], dtype=np.float32, copy=True))
        ys.append((lab[idx] == 1).astype(np.float32))
        ws.append(w[idx])
    X = torch.from_numpy(np.concatenate(xs))
    Y = torch.from_numpy(np.concatenate(ys))
    W = torch.from_numpy(np.concatenate(ws))
    if float(Y.sum()) == 0.0:
        raise RuntimeError("池内没有正块，标签文件可能没读到：" + ",".join(sids[:3]))
    return X, Y, W


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.f = nn.Sequential(nn.Linear(DIM, HID), nn.ReLU(), nn.Dropout(0.3), nn.Linear(HID, 1))

    def forward(self, x):
        return self.f(x).squeeze(-1)


def patch_ap(model, sids, suffix):
    ps, ys = [], []
    model.eval()
    with torch.no_grad():
        for s in sids:
            x, ok, lab, _ = load_parts(s, suffix)
            idx = np.where(ok & (lab >= 0))[0]
            for st in range(0, len(idx), SCORE_BATCH):
                a = np.array(x[idx[st:st + SCORE_BATCH]], dtype=np.float32, copy=True)
                ps.append(torch.sigmoid(model(torch.from_numpy(a).to(DEV))).cpu().numpy())
            ys.append((lab[idx] == 1).astype(int))
    y = np.concatenate(ys)
    if y.min() == y.max():
        return 0.0
    return float(average_precision_score(y, np.concatenate(ps)))


def fit(X, Y, W, seed, val=None, suffix="", epochs=None, verbose=True):
    torch.manual_seed(seed)
    model = Head().to(DEV)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=0.01)
    npos = float(Y.sum())
    pw = torch.tensor([(len(Y) - npos) / max(1.0, npos)], device=DEV)
    best_ap, best_ep, best_sd = -1.0, 0, None
    ep_max = MAX_EPOCH if epochs is None else epochs
    for ep in range(1, ep_max + 1):
        model.train()
        perm = torch.randperm(len(Y))
        tot = 0.0
        for s in range(0, len(Y), BATCH):
            idx = perm[s:s + BATCH]
            logit = model(X[idx].to(DEV))
            loss = nn.functional.binary_cross_entropy_with_logits(
                logit, Y[idx].to(DEV), weight=W[idx].to(DEV), pos_weight=pw, reduction="mean")
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            tot += float(loss.detach()) * len(idx)
        if val is not None and ep >= MIN_EPOCH:
            ap = patch_ap(model, val, suffix)
            if verbose:
                print("    ep%d loss %.4f 内层图块AP %.4f" % (ep, tot / len(Y), ap), flush=True)
            if ap > best_ap:
                best_ap, best_ep = ap, ep
                best_sd = {k: v.detach().clone() for k, v in model.state_dict().items()}
            elif ep - best_ep >= PATIENCE:
                break
        elif verbose:
            print("    ep%d loss %.4f" % (ep, tot / len(Y)), flush=True)
    if best_sd is not None:
        model.load_state_dict(best_sd)
    return model, best_ep, best_ap


def score_logits(model, sid):
    """返回 (块序号, logit)。logit 不饱和，用于排序与阈值扫描。"""
    x, ok, _, _ = load_parts(sid, "")
    idx = np.where(ok)[0]
    model.eval()
    out = np.zeros(len(idx), dtype=np.float32)
    with torch.no_grad():
        for s in range(0, len(idx), SCORE_BATCH):
            a = np.array(x[idx[s:s + SCORE_BATCH]], dtype=np.float32, copy=True)
            out[s:s + SCORE_BATCH] = model(torch.from_numpy(a).to(DEV)).cpu().numpy()
    return idx, out


def pick_inner(pos_trn, neg_trn, ids):
    npos = {s: int(ids[s]["new_pos"] or 0) for s in pos_trn}
    pos = sorted(pos_trn, key=lambda s: -npos[s])
    val_pos = []
    if len(pos) >= 2:
        cand = pos[1:]
        val_pos.append(cand[-1])
        dense = [s for s in cand if npos[s] >= DENSE_POS]
        val_pos.append(dense[0] if dense else cand[0])
        rest = [s for s in cand if s not in val_pos]
        while len(val_pos) < 4 and rest:
            val_pos.append(rest.pop(len(rest) // 2))
    else:
        val_pos = list(pos)

    order = sorted(neg_trn, key=lambda s: -int(ids[s]["blocks"]))
    val_neg = []
    if len(order) >= 2:
        cand = order[1:]
        val_neg.append(cand[-1])
        val_neg.append(cand[0])
        rest = [s for s in cand if s not in val_neg]
        while len(val_neg) < 4 and rest:
            val_neg.append(rest.pop(len(rest) // 2))
    else:
        val_neg = list(order)

    val = val_pos + val_neg
    trn = [s for s in pos_trn + neg_trn if s not in val]
    return trn, val, val_pos, val_neg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", default="A", choices=["A", "B"])
    args = ap.parse_args()
    suffix = "" if args.group == "A" else "B"
    RES = os.path.join(ROOT, "数据", "features", "genbio_folds_" + args.group.lower())
    os.makedirs(os.path.join(RES, "probs"), exist_ok=True)
    os.makedirs(os.path.join(RES, "models"), exist_ok=True)

    t0 = time.time()
    rows = read_rows()
    ids = {r["slide_id"]: r for r in rows}
    folds = {k: [r["slide_id"] for r in rows if r["fold_bal"] == str(k)] for k in range(4)}
    for k in range(4):
        assert len(folds[k]) == 8, "折%d 片数 %d 不对" % (k, len(folds[k]))
    print("组 %s 四折片数均为 8 device %s" % (args.group, DEV), flush=True)

    rec = {"group": args.group, "folds": [], "seeds": SEEDS, "max_epoch": MAX_EPOCH,
           "min_epoch": MIN_EPOCH, "patience": PATIENCE, "dense_pos_threshold": DENSE_POS,
           "pool": {"pos_cap": N_POS, "neg_cap": N_NEG}, "batch": BATCH,
           "ranking_score": "logit", "protocol": "全部有效图块打分，切片分数取三种子平均 logit 后取最高"}
    slice_scores = {}

    for f in range(4):
        outer = folds[f]
        trn = [s for k in range(4) if k != f for s in folds[k]]
        pos_trn = [s for s in trn if ids[s]["label"] == "1"]
        neg_trn = [s for s in trn if ids[s]["label"] == "0"]
        inner_trn, inner_val, val_pos, val_neg = pick_inner(pos_trn, neg_trn, ids)
        print("折%d 内层验证 %s" % (f, inner_val), flush=True)

        X, Y, W = build_pool(inner_trn, seed=600 + f, suffix=suffix)
        npos = int(Y.sum())
        print("折%d 内层训练 %d 片 池 %d 块 正 %d 负 %d pos_weight %.2f" % (
            f, len(inner_trn), len(Y), npos, len(Y) - npos, (len(Y) - npos) / max(1, npos)),
            flush=True)

        fold_rec = {"fold": f, "outer": outer, "inner_trn": inner_trn, "inner_val": inner_val,
                    "pool_inner": int(len(Y)), "pool_inner_pos": npos, "seeds": []}
        best_eps = []
        logits = {s: [] for s in outer}
        block_idx = {}
        for seed in SEEDS:
            m, bep, bap = fit(X, Y, W, seed, val=inner_val, suffix=suffix)
            best_eps.append(bep)
            X2, Y2, W2 = build_pool(trn, seed=700 + f + seed, suffix=suffix)
            npos2 = int(Y2.sum())
            pw2 = (len(Y2) - npos2) / max(1, npos2)
            m2, _, _ = fit(X2, Y2, W2, seed, epochs=bep, verbose=False)
            torch.save(m2.state_dict(), os.path.join(RES, "models", "f%d_s%d.pt" % (f, seed)))
            for s in outer:
                idx, lg = score_logits(m2, s)
                logits[s].append(lg)
                block_idx[s] = idx
            fold_rec["seeds"].append({"seed": seed, "best_ep": bep, "inner_ap": round(bap, 4),
                                      "pool_full": int(len(Y2)), "pool_full_pos": npos2,
                                      "pos_weight": round(pw2, 3)})
            print("  折%d seed%d 选轮次 %d 内层AP %.4f 正 %d pos_weight %.2f" % (
                f, seed, bep, bap, npos2, pw2), flush=True)
            del X2, Y2, W2
            torch.cuda.empty_cache()

        for s in outer:
            avg = np.mean(logits[s], axis=0).astype(np.float32)
            np.save(os.path.join(RES, "probs", s + "_idx.npy"), block_idx[s])
            np.save(os.path.join(RES, "probs", s + "_logit.npy"), avg)
            p = 1.0 / (1.0 + np.exp(-avg.astype(np.float64)))
            np.save(os.path.join(RES, "probs", s + "_prob.npy"), p.astype(np.float32))
            slice_scores[s] = float(np.max(p)) if len(p) else 0.0
        del logits
        fold_rec["best_eps"] = best_eps
        rec["folds"].append(fold_rec)
        print("折%d 完成 %.0fs" % (f, time.time() - t0), flush=True)
        del X, Y, W
        torch.cuda.empty_cache()

    ys = np.array([1 if ids[s]["label"] == "1" else 0 for s in slice_scores])
    ps = np.array([slice_scores[s] for s in slice_scores])
    auc = float(roc_auc_score(ys, ps))
    ap_ = float(average_precision_score(ys, ps))
    best_ba, thr = -1, 0.5
    for t in np.unique(np.round(ps, 6)):
        ba = balanced_accuracy_score(ys, (ps >= t).astype(int))
        if ba > best_ba:
            best_ba, thr = float(ba), float(t)
    cm = {"true_pos": 0, "false_neg": 0, "true_neg": 0, "false_pos": 0}
    preds = []
    for s in sorted(slice_scores):
        y = int(ids[s]["label"])
        pred = int(slice_scores[s] >= thr)
        cm[{(1, 1): "true_pos", (1, 0): "false_neg", (0, 0): "true_neg", (0, 1): "false_pos"}[(y, pred)]] += 1
        preds.append({"slide": s, "label": y, "score": round(slice_scores[s], 6), "pred": pred})
    rec["oof"] = {"slides": int(len(ps)), "pos": int(ys.sum()), "auc": round(auc, 4),
                  "ap": round(ap_, 4), "balacc": round(best_ba, 4), "slice_threshold": round(thr, 6),
                  "confusion": cm,
                  "sensitivity": round(cm["true_pos"] / max(1, cm["true_pos"] + cm["false_neg"]), 4),
                  "specificity": round(cm["true_neg"] / max(1, cm["true_neg"] + cm["false_pos"]), 4)}
    rec["seconds"] = round(time.time() - t0, 1)
    with open(os.path.join(RES, "metrics.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(RES, "slice_predictions.json"), "w", encoding="utf-8") as fh:
        json.dump(preds, fh, ensure_ascii=False, indent=2)
    print("组%s OOF AUC %.4f AP %.4f balAcc %.4f @ %.4f 敏感度 %.4f 特异度 %.4f" % (
        args.group, auc, ap_, best_ba, thr, rec["oof"]["sensitivity"], rec["oof"]["specificity"]),
        flush=True)
    print("写入 %s" % RES, flush=True)


if __name__ == "__main__":
    main()
