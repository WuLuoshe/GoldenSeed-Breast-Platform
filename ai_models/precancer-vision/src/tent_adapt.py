"""Tent 测试时自适应（Test-Time Adaptation）。

原理：推理时用每张图自己的预测熵作为损失，在线微调 LayerNorm 的 affine 参数，
让模型自动适应当前图像的光照/肤色/拍摄风格。不需要重新训练，只在推理时做几步梯度下降。

参考：Wang et al., "Tent: Fully Test-Time Adaptation by Entropy Minimization", ICLR 2021.

为什么适合这个项目：
- 跨人群问题（印度人肤色 vs 中国人肤色 vs 斯里兰卡人肤色）本质是分布偏移
- LayerNorm 的统计量对分布偏移最敏感，只更新它的 affine 参数既轻量又稳定
- 不改变分类头，不改变主干权重，风险极低
"""
from __future__ import annotations

import torch
import torch.nn as nn


def collect_layernorm_params(model: nn.Module) -> list[nn.Parameter]:
    """收集模型中所有 LayerNorm 的 weight 和 bias 参数。

    ViT 的每个 Transformer block 里有 2 个 LayerNorm（attn 前 + mlp 前），
    DINOv3 还有 register token，总共 12 层 × 2 = 24 个 LayerNorm。
    只更新这些参数，参数量极小（约几万），不会过拟合。
    """
    params = []
    for name, module in model.named_modules():
        if isinstance(module, (nn.LayerNorm,)):
            # LayerNorm 的 weight 和 bias
            if module.weight is not None:
                params.append(module.weight)
            if module.bias is not None:
                params.append(module.bias)
    return params


def configure_tent(model: nn.Module) -> tuple[list[nn.Parameter], torch.optim.Optimizer]:
    """把模型配置成 Tent 模式：
    1. 冻结所有参数
    2. 只启用 LayerNorm 的 affine 参数
    3. 返回优化器（AdamW，小学习率）

    用法：
        model.eval()
        params, optimizer = configure_tent(model)
        # 然后每张图做几步熵最小化
    """
    # 第一步：全部冻结
    for param in model.parameters():
        param.requires_grad_(False)

    # 第二步：只放开 LayerNorm 的 affine 参数
    ln_params = collect_layernorm_params(model)
    for p in ln_params:
        p.requires_grad_(True)

    n_param = sum(p.numel() for p in ln_params)
    print(f"[Tent] 启用 LayerNorm 自适应：{len(ln_params)} 个参数张量，共 {n_param/1e3:.1f}K 参数")

    # 第三步：小学习率的 AdamW
    optimizer = torch.optim.AdamW(ln_params, lr=1e-4, weight_decay=0.0)
    return ln_params, optimizer


def entropy_minimization_step(
    model: nn.Module,
    x: torch.Tensor,
    optimizer: torch.optim.Optimizer,
    steps: int = 3,
) -> None:
    """对单张（或一批）图像做几步熵最小化。

    注意：这会修改模型的 LayerNorm 参数，是原地更新。
    每张图开始前，应该先把模型权重恢复到初始状态（或者用备份的方式）。

    参数：
        model: 模型（已经配置成 Tent 模式）
        x: 输入张量，shape (B, C, H, W)
        optimizer: Tent 优化器
        steps: 梯度下降步数，默认 3 步
    """
    model.train()  # 切到 train 模式，让 LayerNorm 用当前 batch 的统计量
    for _ in range(steps):
        optimizer.zero_grad()
        l5, l2 = model(x)
        # 用五分类的熵作为损失（二分类熵可选，这里只用五分类）
        probs = torch.softmax(l5.float(), dim=1)
        entropy = -(probs * torch.log(probs + 1e-8)).sum(dim=1).mean()
        entropy.backward()
        optimizer.step()
    model.eval()  # 切回 eval 模式


def backup_ln_params(model: nn.Module) -> dict[str, torch.Tensor]:
    """备份当前所有 LayerNorm 的参数值（在做 Tent 之前调用）。"""
    backup = {}
    for name, module in model.named_modules():
        if isinstance(module, nn.LayerNorm):
            if module.weight is not None:
                backup[name + ".weight"] = module.weight.data.clone()
            if module.bias is not None:
                backup[name + ".bias"] = module.bias.data.clone()
    return backup


def restore_ln_params(model: nn.Module, backup: dict[str, torch.Tensor]) -> None:
    """恢复备份的 LayerNorm 参数（每张图处理完后调用，避免互相干扰）。"""
    # 先建立 name -> module 的映射
    module_map = {name: mod for name, mod in model.named_modules()}
    for key, val in backup.items():
        mod_name, param_name = key.rsplit(".", 1)
        mod = module_map[mod_name]
        getattr(mod, param_name).data.copy_(val)


class TentPredictor:
    """带 Tent 自适应的推理器封装。

    用法：
        from predict import Predictor
        from tent_adapt import TentPredictor

        base = Predictor("models/current/best.pt")
        tent = TentPredictor(base, tent_steps=3)
        result = tent.predict(img)
    """

    def __init__(self, base_predictor, tent_steps: int = 3, tent_lr: float = 1e-4):
        self.base = base_predictor
        self.tent_steps = tent_steps
        self.tent_lr = tent_lr

        # 配置 Tent：收集 LayerNorm 参数 + 优化器
        self.ln_params, self.optimizer = configure_tent(self.base.model)

        # 备份初始 LayerNorm 参数（每张图处理完后恢复）
        self.initial_backup = backup_ln_params(self.base.model)

        print(f"[TentPredictor] 初始化完成，步数={tent_steps}, lr={tent_lr}")

    def predict(self, img, want_heatmap: bool = False, threshold: float = 0.5):
        """带 Tent 自适应的预测：每张图先做几步熵最小化，再正式预测。"""
        # 1. 恢复初始 LayerNorm 参数（避免上一张图的自适应影响这一张）
        restore_ln_params(self.base.model, self.initial_backup)

        # 2. 用基准尺度的输入做 Tent 自适应
        #    （只做一次，不做多尺度，节省时间）
        x_base = self.base.tf_at(384, img.convert("RGB")).unsqueeze(0).to(self.base.device)
        if self.base.device == "cuda":
            with torch.autocast("cuda", dtype=torch.bfloat16):
                entropy_minimization_step(
                    self.base.model, x_base, self.optimizer, steps=self.tent_steps
                )
        else:
            entropy_minimization_step(
                self.base.model, x_base, self.optimizer, steps=self.tent_steps
            )

        # 3. 用 Tent 自适应后的模型做正式预测（走原来的 TTA 管线）
        result = self.base.predict(img, want_heatmap=want_heatmap, threshold=threshold)

        # 4. 标记这是 Tent 自适应后的结果
        result["tent"] = {
            "enabled": True,
            "steps": self.tent_steps,
            "lr": self.tent_lr,
        }

        return result
