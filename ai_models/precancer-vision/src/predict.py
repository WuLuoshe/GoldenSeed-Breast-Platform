"""推理核心：加载权重，单张图片 -> 结构化结果。

给后端（I）调用，也给 server.py 调用。

用法：
    from predict import Predictor
    p = Predictor("runs/01/dinov3-b-final/partial/seed0_xxx/best.pt")
    r = p.predict(pil_image, want_heatmap=True)
"""
from __future__ import annotations

import base64
import io
import json
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import timm
from PIL import Image, ImageOps
from torchvision import transforms as T

CLASS_NAMES_EN = ["Normal", "OLK", "OLP", "OSF", "OCA"]
CLASS_NAMES_ZH = {
    "Normal": "正常",
    "OLK": "口腔白斑",
    "OLP": "口腔扁平苔藓",
    "OSF": "口腔黏膜下纤维化",
    "OCA": "口腔癌",
}
# 高风险组：需要转诊
HIGH_RISK = {"OLK", "OSF", "OCA"}

DISCLAIMER = "本结果由 AI 模型生成，仅用于辅助提示，不构成诊断，不能替代病理检查与医生判断。"


class DualHead(nn.Module):
    """与训练脚本保持一致的网络结构，缺一个字段权重就加载不上。"""

    def __init__(self, backbone, dim, drop=0.2):
        super().__init__()
        self.backbone = backbone
        self.drop = nn.Dropout(drop)
        self.five = nn.Linear(dim, 5)
        self.risk = nn.Linear(dim, 2)

    def forward(self, x):
        f = self.backbone(x)
        f = self.drop(f)
        return self.five(f), self.risk(f)


class Predictor:
    def __init__(self, ckpt_path: str | Path, device: str | None = None,
                 tent_enabled: bool = False, tent_steps: int = 3, tent_lr: float = 5e-4,
                 tta: bool = True):
        """tta：多尺度+翻转测试时增强。
        实测（2026-11-07 拆解）：
            内部测试（中国）F1 0.8357 → 0.8614（+2.57），建议开启；
            斯里兰卡跨人群 F1 0.6612 → 0.6366（−2.45），未验证人群建议关闭。
        """
        ckpt_path = Path(ckpt_path)
        if not ckpt_path.exists():
            raise FileNotFoundError(f"找不到权重：{ckpt_path}")
        ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
        self.meta = {k: ckpt.get(k) for k in
                     ("arch", "size", "mean", "std", "best_epoch", "val_macro_f1", "letterbox")}

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        arch = ckpt["arch"]
        bb = timm.create_model(arch, pretrained=False, num_classes=0, dynamic_img_size=True)
        self.model = DualHead(bb, bb.num_features)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.to(self.device).eval()

        self.size = ckpt.get("size", 384)
        mean = ckpt.get("mean", [0.485, 0.456, 0.406])
        std = ckpt.get("std", [0.229, 0.224, 0.225])
        # 预处理必须与训练一致：letterbox 模型用等比缩放+中心裁剪，否则训练/推理不匹配
        # 老权重里可能没有该字段，从路径兜底推断
        self.letterbox = bool(ckpt.get("letterbox",
                                       "letterbox" in str(ckpt_path).lower()))
        if self.letterbox:
            self.tf = T.Compose([
                T.Resize(int(self.size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                T.CenterCrop(self.size),
                T.ToTensor(), T.Normalize(mean, std),
            ])
        else:
            self.tf = T.Compose([T.Resize((self.size, self.size)), T.ToTensor(),
                                 T.Normalize(mean, std)])
        self.ckpt_path = str(ckpt_path)
        self._mean, self._std = mean, std
        self.tta = tta         # 多尺度 TTA（384/448/512+翻转）：内部 +2.6，跨人群 −2.5

        # ===== Tent 测试时自适应配置 =====
        self.tent_enabled = tent_enabled
        self.tent_steps = tent_steps
        self.tent_lr = tent_lr
        self._tent_optimizer = None
        self._tent_backup = None
        if tent_enabled:
            self._setup_tent()

        # ===== 转诊阈值（二分类头口径）=====
        # Tent会压缩概率分布，必须用校准后的新阈值
        # 验证集校准：敏感度=1.0时，特异度≈0.12
        self.referral_threshold = 0.024 if tent_enabled else 0.195

        # 温度校准 + 保形阈值：与权重同目录的 calibration.json，或 models/current/
        self.temperature = 1.0
        self.conformal_q = None
        for cand in (Path(ckpt_path).parent / "calibration.json",
                     Path("models/current/calibration.json")):
            if cand.exists():
                try:
                    cal = json.loads(cand.read_text(encoding="utf-8"))
                    self.temperature = float(cal.get("temperature", 1.0))
                    self.conformal_q = float(cal["conformal_q"])
                    self.calibration_source = str(cand)
                    break
                except Exception:
                    continue

    def _setup_tent(self):
        """配置 Tent：冻结所有参数，只启用 LayerNorm 的 affine 参数。"""
        # 冻结所有参数
        for p in self.model.parameters():
            p.requires_grad_(False)

        # 收集 LayerNorm 参数
        ln_params = []
        for module in self.model.modules():
            if isinstance(module, (nn.LayerNorm,)):
                if module.weight is not None:
                    ln_params.append(module.weight)
                if module.bias is not None:
                    ln_params.append(module.bias)

        for p in ln_params:
            p.requires_grad_(True)

        self._tent_optimizer = torch.optim.AdamW(ln_params, lr=self.tent_lr, weight_decay=0.0)

        # 备份初始 LayerNorm 参数（每张图处理完后恢复）
        self._tent_backup = {}
        for name, module in self.model.named_modules():
            if isinstance(module, nn.LayerNorm):
                if module.weight is not None:
                    self._tent_backup[name + ".weight"] = module.weight.data.clone()
                if module.bias is not None:
                    self._tent_backup[name + ".bias"] = module.bias.data.clone()

        n_param = sum(p.numel() for p in ln_params)
        print(f"[Tent] 已启用：{len(ln_params)} 个参数张量，共 {n_param/1e3:.1f}K 参数，"
              f"步数={self.tent_steps}, lr={self.tent_lr}")

    def _restore_tent(self):
        """恢复初始 LayerNorm 参数（每张图开始前调用）。"""
        if not self.tent_enabled:
            return
        module_map = {name: mod for name, mod in self.model.named_modules()}
        for key, val in self._tent_backup.items():
            mod_name, param_name = key.rsplit(".", 1)
            module_map[mod_name].__getattr__(param_name).data.copy_(val)

    def _tent_adapt(self, x: torch.Tensor):
        """对单张图做几步熵最小化。"""
        if not self.tent_enabled:
            return
        self.model.train()
        for _ in range(self.tent_steps):
            self._tent_optimizer.zero_grad()
            l5, _ = self.model(x)
            probs = torch.softmax(l5.float(), dim=1)
            entropy = -(probs * torch.log(probs + 1e-8)).sum(dim=1).mean()
            entropy.backward()
            self._tent_optimizer.step()
        self.model.eval()

    @torch.no_grad()
    def embed(self, img: Image.Image) -> "np.ndarray":
        """取骨干特征向量，供 OOD 检测使用。"""
        x = self.tf(img.convert("RGB")).unsqueeze(0).to(self.device)
        if self.device == "cuda":
            with torch.autocast("cuda", dtype=torch.bfloat16):
                f = self.model.backbone(x)
        else:
            f = self.model.backbone(x)
        return f.float().cpu().numpy()[0]

    def tf_at(self, size: int, img: Image.Image) -> "torch.Tensor":
        """按指定尺度做与训练一致的预处理（letterbox 或拉伸）。"""
        cache = self.__dict__.setdefault("_tf_cache", {})
        if size not in cache:
            if self.letterbox:
                cache[size] = T.Compose([
                    T.Resize(int(size * 1.33), interpolation=T.InterpolationMode.BICUBIC),
                    T.CenterCrop(size), T.ToTensor(), T.Normalize(self._mean, self._std)])
            else:
                cache[size] = T.Compose([T.Resize((size, size)), T.ToTensor(),
                                         T.Normalize(self._mean, self._std)])
        return cache[size](img.convert("RGB"))

    def predict(self, img: Image.Image, want_heatmap: bool = False,
                threshold: float | None = None, tta: bool | None = None) -> dict:
        img = img.convert("RGB")
        t0 = time.time()
        use_tta = self.tta if tta is None else tta
        if threshold is None:
            threshold = self.referral_threshold

        # Tent 自适应：先恢复初始参数，再用基准尺度做几步熵最小化
        if self.tent_enabled:
            self._restore_tent()
            x_tent = self.tf_at(self.size, img).unsqueeze(0).to(self.device)
            if self.device == "cuda":
                with torch.autocast("cuda", dtype=torch.bfloat16):
                    self._tent_adapt(x_tent)
            else:
                self._tent_adapt(x_tent)

        # 多尺度 TTA：384/448/512 + 384 翻转，概率平均
        # 实测内部 F1 +1.0（3 种子一致），代价约 +8% 延迟
        p5s, prs = [], []
        combos = [(384, False), (448, False), (512, False), (384, True)] if use_tta \
            else [(self.size, False)]
        with torch.no_grad():
            for s, fl in combos:
                src = ImageOps.mirror(img) if fl else img
                xs = self.tf_at(s, src).unsqueeze(0).to(self.device)
                if self.device == "cuda":
                    with torch.autocast("cuda", dtype=torch.bfloat16):
                        l5, l2 = self.model(xs)
                else:
                    l5, l2 = self.model(xs)
                if s == self.size and not fl:
                    logits5, logits2 = l5, l2          # 热力图用基准尺度
                    x_base = xs                        # 热力图需要输入张量
                p5s.append(torch.softmax(l5.float(), 1)[0].cpu().numpy())
                prs.append(float(torch.softmax(l2.float(), 1)[0, 1].cpu()))

        prob5 = np.mean(p5s, axis=0)
        prob_risk = float(np.mean(prs))

        # 温度校准：对平均后的概率做幂次校正（T<1 表示原模型偏保守）
        prob5_cal = prob5
        if self.temperature and self.temperature != 1.0:
            z = np.log(np.clip(prob5, 1e-9, None)) / self.temperature
            z -= z.max()
            e = np.exp(z)
            prob5_cal = e / e.sum()

        top = int(prob5_cal.argmax())
        top_name = CLASS_NAMES_EN[top]
        is_high = prob_risk >= threshold

        # 保形预测集：只保留概率 >= 1-q 的类别（至少含 argmax）
        pred_set = []
        abstain = False
        if self.conformal_q is not None:
            keep = np.where(prob5_cal >= 1.0 - self.conformal_q)[0]
            if len(keep) == 0:
                keep = np.array([top])
            pred_set = [CLASS_NAMES_EN[int(i)] for i in keep]
            abstain = len(pred_set) > 1

        result = {
            "five_class": {CLASS_NAMES_EN[i]: round(float(prob5_cal[i]), 4) for i in range(5)},
            "top_class": top_name,
            "top_class_zh": CLASS_NAMES_ZH[top_name],
            "confidence": round(float(prob5_cal[top]), 4),
            "prediction_set": pred_set,
            "abstain": abstain,
            "calibration": {"temperature": self.temperature,
                            "conformal_q": self.conformal_q},
            "risk": {
                "score": round(prob_risk, 4),
                "level": "high" if is_high else "low",
                "threshold": threshold,
                "calibrated_for": "tent" if self.tent_enabled else "baseline",
            },
            "decision": "建议转诊至口腔科进一步检查" if is_high else "未提示高风险，建议常规观察",
            "latency_ms": int((time.time() - t0) * 1000),
            "model": {
                "arch": self.meta["arch"],
                "size": self.size,
                "val_macro_f1": self.meta.get("val_macro_f1"),
                "checkpoint": Path(self.ckpt_path).name,
                "tent_enabled": self.tent_enabled,
                "tent_steps": self.tent_steps if self.tent_enabled else 0,
            },
            "disclaimer": DISCLAIMER,
        }

        if want_heatmap:
            try:
                from gradcam import ViTGradCAM, overlay
                # 热力图必须开梯度：单独做一次前向 + 反向
                with torch.enable_grad():
                    cam = ViTGradCAM(self.model)(x_base.clone().float(), class_idx=top)
                rgb = np.asarray(img.resize((self.size, self.size)))
                vis = overlay(rgb, cam)
                buf = io.BytesIO()
                Image.fromarray(vis).save(buf, format="PNG")
                result["heatmap_png_base64"] = base64.b64encode(buf.getvalue()).decode()
                result["heatmap_hint"] = (
                    f"热力图高亮区域为模型判断为「{CLASS_NAMES_ZH[top_name]}」时关注的位置，"
                    "属于注意力示意，不是病灶精确轮廓。"
                )
            except Exception as e:
                result["heatmap_error"] = f"{type(e).__name__}: {e}"

        return result


if __name__ == "__main__":
    import sys

    ckpt = sys.argv[1]
    img_path = sys.argv[2]
    p = Predictor(ckpt)
    r = p.predict(Image.open(img_path), want_heatmap=True)
    r.pop("heatmap_png_base64", None)
    print(json.dumps(r, ensure_ascii=False, indent=2))
