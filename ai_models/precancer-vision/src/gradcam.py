"""Grad-CAM：为 ViT 生成热力图，标出模型"在看哪儿"。

用法：
    from gradcam import ViTGradCAM
    cam = ViTGradCAM(model)              # model 是 DualHead
    heat = cam(pil_image, class_idx=1)   # 返回 HxW 的 0~1 热力图
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F


class ViTGradCAM:
    """针对 timm ViT 的 Grad-CAM。

    挂在最后一个 Transformer block 的输出上，取 patch token 的激活与梯度。
    """

    def __init__(self, model, block_attr: str = "blocks"):
        self.model = model
        self.backbone = model.backbone
        blocks = getattr(self.backbone, block_attr)
        self.target_layer = list(blocks)[-1]
        self.feat = None
        self.grad = None
        self._h1 = self.target_layer.register_forward_hook(self._forward_hook)
        self._h2 = self.target_layer.register_full_backward_hook(self._backward_hook)

    def _forward_hook(self, module, inp, out):
        # timm ViT block 输出可能带中间的 attn 信息，取 tensor
        self.feat = out[0] if isinstance(out, (tuple, list)) else out

    def _backward_hook(self, module, grad_in, grad_out):
        g = grad_out[0] if isinstance(grad_out, (tuple, list)) else grad_out
        self.grad = g

    def remove(self):
        self._h1.remove()
        self._h2.remove()

    def __call__(self, x: torch.Tensor, class_idx: int | None = None) -> np.ndarray:
        """x: [1,3,H,W] 已归一化。返回 [H,W] 的 0~1 热力图（已做翻转平均 + 平滑）。"""
        return self.averaged(x, class_idx)

    def _raw_cam(self, x: torch.Tensor, class_idx: int | None = None) -> torch.Tensor:
        """原始 CAM（网格尺寸，未上采样）。"""
        self.model.eval()
        self.model.zero_grad(set_to_none=True)
        x = x.requires_grad_(True)

        logits5, _ = self.model(x)
        if class_idx is None:
            class_idx = int(logits5.argmax(1))
        logits5[0, class_idx].backward()

        if self.feat is None or self.grad is None:
            raise RuntimeError("没抓到梯度，检查 hooks 是否挂对")

        feat, grad = self.feat, self.grad

        # 跳过前缀 token：CLS + 可能的 register token（DINOv3 有 4 个）
        n_prefix = getattr(self.backbone, "num_prefix_tokens", None)
        if n_prefix is None:
            n_prefix = 1
        tokens, grads = feat[0, n_prefix:], grad[0, n_prefix:]
        n = tokens.shape[0]
        side = int(round(n ** 0.5))
        if side * side != n:
            raise RuntimeError(
                f"token 数 {n} 不是完全平方数（前缀 token 猜成 {n_prefix}），无法还原成方阵")

        weights = grads.mean(dim=0)                     # [C]
        cam = torch.relu((tokens * weights).sum(-1))    # [N]
        return cam.reshape(side, side)

    def averaged(self, x: torch.Tensor, class_idx: int | None = None,
                 n_flip: bool = True) -> np.ndarray:
        """翻转平均：Grad-CAM 在 ViT 上梯度噪声大，平均一次能明显降噪。"""
        cams = [self._raw_cam(x, class_idx)]
        if n_flip:
            cams.append(self._raw_cam(torch.flip(x, dims=[3]), class_idx).flip(-1))
        cam = torch.stack(cams).mean(0)

        k = 5
        g = torch.exp(-((torch.arange(k) - k // 2) ** 2).float() / (2 * 1.2 ** 2))
        g = g / g.sum()
        kernel = ((g[:, None] @ g[None, :])[None, None]).to(cam.device)
        cam = F.conv2d(cam[None, None], kernel, padding=k // 2)[0, 0]
        cam = torch.clamp(cam, min=0)
        if cam.max() > 1e-8:
            cam = cam / cam.max()
        return cam.detach().cpu().numpy()


def overlay(img_rgb: np.ndarray, cam: np.ndarray, alpha: float = 0.5,
            gamma: float = 2.2, thresh: float = 0.6,
            stretch: float = 99.0) -> np.ndarray:
    """只给高响应区域着色，保留原图细节。

    img_rgb: [H,W,3] 0~255；cam: [H,W] 0~1
    gamma 越大越"聚焦"，thresh 以下不着色。

    显示参数说明（2026-11-10 调整）：
        CAM 原始分辨率只有 24×24，旧参数（p95 拉伸 + thresh 0.25 + 开平方）
        会把约 40% 画面染色，看起来像"乱标"。现改为 p99 拉伸 + thresh 0.6 + gamma 2.2，
        只呈现响应最强的几个百分点。
        **这只是显示口径，不改变模型定位能力**（实测 pointing 62.1%、IoU 0.281）。
    """
    import matplotlib

    h, w = img_rgb.shape[:2]
    if cam.shape[:2] != (h, w):
        cam = np.array(
            torch.nn.functional.interpolate(
                torch.from_numpy(cam)[None, None].float(),
                size=(h, w), mode="bilinear", align_corners=False)[0, 0])

    cam = np.clip(cam, 0, 1)
    # 百分位拉伸：Grad-CAM 响应通常很分散，按 p99 归一化只留最强的一小片
    p = float(np.percentile(cam, stretch))
    if p > 1e-6:
        cam = np.clip(cam / p, 0, 1)
    cam = cam ** gamma
    mask = np.clip((cam - thresh) / max(1e-6, 1.0 - thresh), 0, 1)
    heat = matplotlib.colormaps["jet"](cam)[..., :3]
    a = (mask * alpha)[..., None]
    out = (img_rgb / 255.0) * (1 - a) + heat * a
    return np.clip(out * 255, 0, 255).astype(np.uint8)


def side_by_side(img_rgb: np.ndarray, vis: np.ndarray, gap: int = 8) -> np.ndarray:
    """原图 | 热力图 并排，便于报告展示。"""
    h = max(img_rgb.shape[0], vis.shape[0])
    sep = np.full((h, gap, 3), 255, dtype=np.uint8)
    return np.concatenate([img_rgb, sep, vis], axis=1)
