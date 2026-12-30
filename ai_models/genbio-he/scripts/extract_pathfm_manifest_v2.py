"""GenBio-PathFM 图块特征提取：按 v9 名单驱动，逐片记录坐标、有效图块、特征和标签。

读层规则：在两轴 MPP 都不粗于 0.50 的层里选最粗一层。
读窗规则：coords 为 L0 的 512 框左上角，以框中心为采样中心，按 112 um 视野换算读窗。
有效标记：读窗越过原图边界的块记为无效，不读取、不出特征，行内留零，训练与评分按掩码排除。
输出：{sid}_pathfm.npy 形状 [块数, 4608] fp16，{sid}_valid.npy 布尔，{sid}_meta.json。
"""
import argparse
import csv
import json
import os
import queue
import threading
import time

import numpy as np
import torch
from PIL import Image
import openslide

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models", "genbio-pathfm")
FEAT = os.path.join(ROOT, "数据", "features", "Camelyon16_MIL")
IMG = os.path.join(ROOT, "数据", "CAMELYON16", "images")
OUT = os.path.join(ROOT, "数据", "features", "pathfm_dev")
LEGACY = os.path.join(ROOT, "数据", "features", "pathfm_three")
CSV_PATH = os.path.join(ROOT, "张斌_HE模型启动", "名单_v9_40张.csv")

TARGET_MPP = 0.50
SIZE = 224
MEAN = np.array([0.697, 0.575, 0.728], dtype=np.float32)
STD = np.array([0.188, 0.240, 0.187], dtype=np.float32)
BATCH = 4          # v2：实测批大小对本卡无加速（见 bench_pathfm.json），默认保持 4 以与 129 张冻结口径一致
PREFETCH = 2       # 预取队列深度（以批为单位）
BOX = 512


def pick_level(sl):
    mpp0 = float(sl.properties["openslide.mpp-x"])
    if not np.isfinite(mpp0) or mpp0 <= 0:
        raise ValueError(f"Unsupported sampling: invalid level-0 MPP {mpp0}")
    best = (0, mpp0, 1.0)
    for lvl, dims in enumerate(sl.level_dimensions):
        s = sl.dimensions[0] / dims[0]
        mpp = mpp0 * s
        if mpp <= TARGET_MPP + 1e-9:
            best = (lvl, mpp, s)
    return best


def geometry(sl, n):
    """返回 (level, mpp, scale, read_px, read_l0, off)。"""
    lvl, mpp, scale = pick_level(sl)
    read_px = int(round(SIZE * TARGET_MPP / mpp))
    if read_px < 1:
        raise ValueError(f"Unsupported sampling: MPP {mpp} yields read_px={read_px}")
    read_l0 = read_px * scale
    off = int((BOX - read_l0) // 2)
    return lvl, mpp, scale, read_px, read_l0, off


def validity(coords, read_l0, off, W, H):
    sx = coords[:, 0].astype(np.int64) + off
    sy = coords[:, 1].astype(np.int64) + off
    ok = (sx >= 0) & (sy >= 0) & (sx + read_l0 <= W) & (sy + read_l0 <= H)
    return ok, sx, sy


def read_tile(slide, x, y, level, read_px):
    image = slide.read_region((int(x), int(y)), level, (read_px, read_px)).convert("RGB")
    image = image.resize((SIZE, SIZE), Image.BILINEAR)
    pixels = (np.asarray(image, dtype=np.float32) / 255.0 - MEAN) / STD
    return np.ascontiguousarray(pixels.transpose(2, 0, 1))


def load_encoder(model_dir=MODEL_DIR):
    from transformers import AutoModel

    model = AutoModel.from_pretrained(model_dir, trust_remote_code=True,
                                     local_files_only=True, dtype=torch.float16)
    return model.to("cuda").eval()


def encode_tiles(model, tiles):
    batch = torch.from_numpy(np.stack(tiles)).to("cuda", dtype=torch.float16, non_blocking=True)
    with torch.inference_mode():
        return model(batch).float().cpu().numpy().astype(np.float16)


def read_manifest(path=None):
    with open(path or CSV_PATH, encoding="utf-8-sig") as f:
        return {r["slide_id"]: r for r in csv.DictReader(f)}


def find_existing(sid, n):
    for d in (OUT, LEGACY):
        p = os.path.join(d, sid + "_pathfm.npy")
        if os.path.exists(p):
            try:
                arr = np.load(p, mmap_mode="r")
                if arr.shape[0] == n:
                    return p
            except Exception:
                pass
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slides", default="", help="逗号分隔的切片 ID，留空则跑名单里所有有原图且未完成的片")
    ap.add_argument("--reuse", action="store_true", help="复用已有特征，只补有效性掩码与元数据")
    ap.add_argument("--manifest", default="", help="名单 CSV 路径，留空用 40 张开发名单")
    ap.add_argument("--out", default="", help="特征输出目录，留空用 pathfm_dev")
    ap.add_argument("--batch", type=int, default=4, help="每批 RGB 图块数，默认 4，有效批为 3 倍")
    ap.add_argument("--compile", action="store_true", help="启用 torch.compile，失败自动回退")
    ap.add_argument("--no-prefetch", action="store_true", help="关闭解码预取线程，退回同步读写")
    args = ap.parse_args()

    global OUT, BATCH
    BATCH = max(1, args.batch)
    if args.out:
        OUT = args.out
    os.makedirs(OUT, exist_ok=True)
    man = read_manifest(args.manifest or None)
    if args.slides:
        sids = [s.strip() for s in args.slides.split(",") if s.strip()]
    else:
        sids = [s for s, r in man.items() if os.path.exists(os.path.join(IMG, s + ".tif"))]

    todo = []
    for s in sids:
        tif = os.path.join(IMG, s + ".tif")
        co = os.path.join(FEAT, "coords", s + ".npy")
        pl = os.path.join(FEAT, "patch_labels", s + ".npy")
        if not os.path.exists(tif) or not os.path.exists(co):
            print("%s 缺原图或坐标，跳过" % s, flush=True)
            continue
        if s not in man:
            print("%s 不在名单内，跳过" % s, flush=True)
            continue
        todo.append((s, tif, co, pl))

    need_model = any(find_existing(s, len(np.load(co, mmap_mode="r"))) is None for s, _, co, _ in todo)
    model = None
    if need_model and not args.reuse:
        t0 = time.time()
        model = load_encoder()
        print("model loaded %.1fs" % (time.time() - t0), flush=True)
        torch.backends.cudnn.benchmark = True
        if args.compile:
            try:
                model = torch.compile(model, mode="max-autotune", fullgraph=False)
                print("torch.compile 已启用", flush=True)
            except Exception as e:
                print("torch.compile 不可用，回退普通模式：%s" % e, flush=True)
        try:
            with torch.inference_mode():
                dummy = torch.zeros((BATCH, 3, SIZE, SIZE), dtype=torch.float16, device="cuda")
                model(dummy)
            torch.cuda.synchronize()
            print("预热完成 批 %d 有效批 %d 峰值显存 %.2f GiB" % (
                BATCH, BATCH * 3, torch.cuda.max_memory_allocated() / 2 ** 30), flush=True)
        except Exception as e:
            print("预热失败：%s" % e, flush=True)

    records = []
    for s, tif, co, pl in todo:
        r = man[s]
        coords = np.load(co)
        n = len(coords)
        sl = openslide.OpenSlide(tif)
        lvl, mpp, scale, read_px, read_l0, off = geometry(sl, n)
        W, H = sl.dimensions
        ok, sx, sy = validity(coords, read_l0, off, W, H)
        n_valid = int(ok.sum())
        print("%s %s 折%s：level %d mpp %.6f read %dpx off %d 共 %d 块 有效 %d 无效 %d" % (
            s, r["group"], r["fold"] or "-", lvl, mpp, read_px, off, n, n_valid, n - n_valid), flush=True)

        existing = find_existing(s, n)
        if existing:
            feat = np.load(existing, mmap_mode="r")
            if existing.startswith(OUT):
                feat = np.load(existing)
            else:
                feat = np.array(np.load(existing), copy=True)
                np.save(os.path.join(OUT, s + "_pathfm.npy"), feat)
                print("  从 %s 复制特征到 pathfm_dev" % LEGACY, flush=True)
            status = "reused"
            dt = 0.0
        else:
            feat = np.zeros((n, 4608), dtype=np.float16)
            t_start = time.time()
            todo_idx = np.flatnonzero(ok)
            n_todo = len(todo_idx)

            def one(i):
                return read_tile(sl, sx[i], sy[i], lvl, read_px)

            def run_batch(buf, idxs):
                if buf:
                    feat[idxs] = encode_tiles(model, buf)

            if args.no_prefetch:
                buf, idxs, done = [], [], 0
                for i in todo_idx:
                    buf.append(one(int(i)))
                    idxs.append(int(i))
                    done += 1
                    if len(buf) >= BATCH:
                        run_batch(buf, idxs)
                        buf, idxs = [], []
                    if done % 500 == 0:
                        el = time.time() - t_start
                        print("  %d/%d %.0fs %.1f 块/秒" % (done, n_todo, el, done / el), flush=True)
                run_batch(buf, idxs)
            else:
                q = queue.Queue(maxsize=max(2, PREFETCH) * BATCH)

                def producer():
                    try:
                        for i in todo_idx:
                            q.put((int(i), one(int(i))))
                    except Exception as e:
                        print("  预取线程异常：%s" % e, flush=True)
                    finally:
                        q.put(None)

                th = threading.Thread(target=producer, daemon=True)
                th.start()
                buf, idxs, done = [], [], 0
                while True:
                    item = q.get()
                    if item is None:
                        break
                    i, arr = item
                    buf.append(arr)
                    idxs.append(i)
                    done += 1
                    if len(buf) >= BATCH:
                        run_batch(buf, idxs)
                        buf, idxs = [], []
                    if done % 500 == 0:
                        el = time.time() - t_start
                        print("  %d/%d %.0fs %.1f 块/秒" % (done, n_todo, el, done / el), flush=True)
                run_batch(buf, idxs)
                th.join(timeout=10)
            dt = time.time() - t_start
            np.save(os.path.join(OUT, s + "_pathfm.npy"), feat)
            status = "extracted"

        np.save(os.path.join(OUT, s + "_valid.npy"), ok)
        labels = np.load(pl) if os.path.exists(pl) else np.zeros(n, dtype=np.int8)
        n_pos_valid = int((labels[ok] > 0).sum()) if n_valid else 0
        rec = {"slide": s, "group": r["group"], "use": r["use"], "fold": r["fold"],
               "slide_label": int(r["label"]), "status": status,
               "blocks": n, "valid_blocks": n_valid, "invalid_blocks": n - n_valid,
               "patch_positive_valid": n_pos_valid,
               "patch_positive_rate_valid": round(n_pos_valid / n_valid, 6) if n_valid else 0.0,
               "label_source": "uni_512box_provisional",
               "level": lvl, "level_mpp": round(mpp, 6), "scale": scale,
               "read_px": read_px, "read_l0": read_l0, "offset_l0": off,
               "effective_mpp": round(read_px * mpp / SIZE, 5),
               "footprint_um": round(read_px * mpp, 2),
               "tif_gib": round(os.path.getsize(tif) / 2 ** 30, 3),
               "seconds": round(dt, 1),
               "shape": list(feat.shape), "dtype": "float16",
               "nan": bool(np.isnan(np.asarray(feat[np.where(ok)[0][:2000]] if n_valid else feat[:1], dtype=np.float32)).any())}
        with open(os.path.join(OUT, s + "_meta.json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=2)
        print("  %s 完成 有效 %d 块 正块 %d 阳性率 %.4f %s %.0fs" % (
            s, n_valid, n_pos_valid, rec["patch_positive_rate_valid"], status, dt), flush=True)
        records.append(rec)
        sl.close()

    summ = os.path.join(OUT, "summary.json")
    old = []
    if os.path.exists(summ):
        with open(summ, encoding="utf-8") as f:
            old = json.load(f)
    keep = {r["slide"]: r for r in old}
    for r in records:
        keep[r["slide"]] = r
    with open(summ, "w", encoding="utf-8") as f:
        json.dump(sorted(keep.values(), key=lambda r: r["slide"]), f, ensure_ascii=False, indent=2)
    print("本次处理 %d 片，累计 %d 片" % (len(records), len(keep)), flush=True)


if __name__ == "__main__":
    main()
