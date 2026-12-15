"""模型工厂：timm 骨干 + 双头(五分类 / 高风险二分类) + 可选的局部解冻。

8 GB 显存下的现实约束:
- 全量微调 ViT-L 不可能; ConvNeXt-T / ViT-B 全量微调在 384px、bs<=16、bf16 AMP 下可以
- 数据只有 1.3k 级别, 全量微调极易过拟合 -> 默认"冻结骨干 + 逐步解冻"
"""
from __future__ import annotations

import torch
import torch.nn as nn
import timm


class DualHead(nn.Module):
    """共享骨干，两个分类头。

    five: 5 类病变分型 (Normal/OLK/OLP/OSF/OCA)
    risk: 是否高风险需转诊 (OLK/OSF/OCA = 1)
    """

    def __init__(self, backbone: str, num_classes: int = 5, drop: float = 0.2, pretrained: bool = True):
        super().__init__()
        self.backbone = timm.create_model(
            backbone, pretrained=pretrained, num_classes=0, drop_rate=drop
        )
        feat = self.backbone.num_features
        self.five = nn.Linear(feat, num_classes)
        self.risk = nn.Linear(feat, 2)

    def forward(self, x: torch.Tensor) -> dict[str, torch.Tensor]:
        f = self.backbone(x)
        return {"five": self.five(f), "risk": self.risk(f)}

    def head_parameters(self):
        return list(self.five.parameters()) + list(self.risk.parameters())


def set_backbone_trainable(model: DualHead, mode: str) -> list[nn.Parameter]:
    """mode: 'frozen' 只训头 | 'last1'/'last2' 解冻最后 N 个 stage | 'full' 全量"""
    for p in model.backbone.parameters():
        p.requires_grad = False

    if mode == "full":
        for p in model.backbone.parameters():
            p.requires_grad = True
    elif mode.startswith("last"):
        n = int(mode[-1])
        # timm 的 ConvNeXt/ViT 都用 stages / blocks 列表
        blocks = None
        for attr in ("stages", "blocks", "layers"):
            if hasattr(model.backbone, attr):
                blocks = getattr(model.backbone, attr)
                break
        if blocks is not None:
            for blk in list(blocks)[-n:]:
                for p in blk.parameters():
                    p.requires_grad = True
        # 归一化层和最后的 stem 也放开，避免特征分布错位
        for name, p in model.backbone.named_parameters():
            if "norm" in name.lower() and p.ndim <= 2:
                p.requires_grad = True

    params = [p for p in model.parameters() if p.requires_grad]
    n_tr = sum(p.numel() for p in params)
    n_all = sum(p.numel() for p in model.parameters())
    print(f"[model] 可训练参数 {n_tr/1e6:.2f}M / 总参数 {n_all/1e6:.2f}M  ({100*n_tr/n_all:.1f}%)")
    return params


def build(backbone: str = "convnext_tiny", pretrained: bool = True) -> DualHead:
    return DualHead(backbone, pretrained=pretrained)


def count_params(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters())
