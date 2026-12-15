"""口腔病灶框标注工具（轻量，无需安装任何东西）。

为什么自己写：LabelImg 1.8.1 的 Windows 打包版在 Python 3.13 / 新 Windows 上会报
"Can't load frozen modules"，跑不起来。这个工具只依赖 tkinter + Pillow，稳定可用。

功能：
    - 打开一个图片目录，逐张标注
    - 自动加载已有的 YOLO txt（我们给的 AI 预标注）
    - 拖动画新框 / 拖动框内移动 / 拖角点缩放
    - 键盘快捷键，自动保存
    - 类别固定为 0（lesion）

用法：
    python src/annotate_gui.py --images datasets/pilot100/images \
                               --labels datasets/pilot100/final_labels

快捷键：
    拖拽空白处      画新框
    点框内拖动      移动
    拖角点          缩放
    Delete          删除选中框
    A / D           上一张 / 下一张
    S               保存
    Q               退出
"""
from __future__ import annotations

import argparse
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from PIL import Image, ImageTk

MAXW, MAXH = 1000, 720
HANDLE = 8


def load_yolo(p: Path):
    """YOLO txt → [[cx,cy,w,h], ...]（归一化）"""
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.split()
            if len(s) >= 5:
                out.append([float(x) for x in s[1:5]])
    return out


class App:
    def __init__(self, root: tk.Tk, images: list[Path], label_dir: Path):
        self.root = root
        self.images = images
        self.label_dir = label_dir
        self.label_dir.mkdir(parents=True, exist_ok=True)
        self.i = 0
        self.boxes: list[list[float]] = []      # 归一化 cx,cy,w,h
        self.sel = -1
        self.scale = 1.0
        self.ox = self.oy = 0
        self.drag = None

        root.title("口腔病灶标注工具")
        root.geometry(f"{MAXW+220}x{MAXH+40}+60+40")
        root.attributes("-topmost", True)
        root.lift()
        root.after(300, lambda: root.attributes("-topmost", False))   # 3 秒后取消置顶，免得挡别的窗口
        self.canvas = tk.Canvas(root, width=MAXW, height=MAXH, bg="#222")
        self.canvas.pack(side=tk.LEFT)
        self.info = tk.Label(root, text="", font=("Microsoft YaHei", 11), justify=tk.LEFT)
        self.info.pack(side=tk.RIGHT, fill=tk.Y, padx=10, pady=10, anchor="n")
        self.help = tk.Label(root, font=("Microsoft YaHei", 9), justify=tk.LEFT,
                             text=("操作：\n"
                                   "拖空白处 = 画新框\n"
                                   "拖框内 = 移动\n"
                                   "拖角点 = 缩放\n"
                                   "Delete = 删除选中\n"
                                   "A/D = 上/下一张\n"
                                   "S = 保存\n"
                                   "Q = 退出\n\n"
                                   "正常图：全部删空\n"
                                   "后按 S 保存"))
        self.help.pack(side=tk.RIGHT, anchor="n", padx=10, pady=(180, 10))

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Delete>", lambda e: self.delete_sel())
        root.bind("a", lambda e: self.nav(-1))
        root.bind("d", lambda e: self.nav(1))
        root.bind("s", lambda e: self.save())
        root.bind("q", lambda e: self.quit())
        root.focus_force()

        self.load(0)

    # ---------- 载入 ----------
    def load(self, idx: int) -> None:
        self.i = max(0, min(idx, len(self.images) - 1))
        p = self.images[self.i]
        self.img = Image.open(p).convert("RGB")
        self.W, self.H = self.img.size
        self.scale = min(MAXW / self.W, MAXH / self.H, 1.0)
        self.disp = self.img.resize((int(self.W * self.scale), int(self.H * self.scale)),
                                    Image.BICUBIC)
        self.tk_img = ImageTk.PhotoImage(self.disp)
        self.canvas.config(width=self.disp.width, height=self.disp.height)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.tk_img)
        self.boxes = load_yolo(self.label_dir / (p.stem + ".txt"))
        self.sel = -1
        self.redraw()
        n = len(self.boxes)
        self.root.title(f"口腔病灶标注工具 — 第 {self.i+1}/{len(self.images)} 张 — {p.name}")
        self.info.config(text=(f"第 {self.i+1} / {len(self.images)} 张\n\n"
                               f"{p.name}\n"
                               f"尺寸 {self.W} x {self.H}\n\n"
                               f"当前框数：{n}\n"
                               f"{'（空白图）' if n==0 else ''}"))

    def redraw(self) -> None:
        self.canvas.delete("box")
        for k, (cx, cy, w, h) in enumerate(self.boxes):
            x0, y0 = self.to_canvas(cx - w / 2, cy - h / 2)
            x1, y1 = self.to_canvas(cx + w / 2, cy + h / 2)
            col = "#00e5ff" if k == self.sel else "#ffeb3b"
            self.canvas.create_rectangle(x0, y0, x1, y1, outline=col,
                                         width=3 if k == self.sel else 2, tags="box")
            if k == self.sel:
                for hx, hy in self.handles(x0, y0, x1, y1):
                    self.canvas.create_rectangle(hx - HANDLE // 2, hy - HANDLE // 2,
                                                 hx + HANDLE // 2, hy + HANDLE // 2,
                                                 fill=col, outline="", tags="box")

    # ---------- 坐标换算 ----------
    def to_canvas(self, nx: float, ny: float):
        return nx * self.W * self.scale, ny * self.H * self.scale

    def to_norm(self, px: float, py: float):
        return px / (self.W * self.scale), py / (self.H * self.scale)

    @staticmethod
    def handles(x0, y0, x1, y1):
        return [(x0, y0), (x1, y0), (x0, y1), (x1, y1),
                ((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1),
                (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)]

    # ---------- 交互 ----------
    def on_press(self, e):
        self.canvas.focus_set()
        # 先判是否点中选中框的角点
        if self.sel >= 0:
            cx, cy, w, h = self.boxes[self.sel]
            x0, y0 = self.to_canvas(cx - w / 2, cy - h / 2)
            x1, y1 = self.to_canvas(cx + w / 2, cy + h / 2)
            for hx, hy in self.handles(x0, y0, x1, y1):
                if abs(e.x - hx) <= HANDLE and abs(e.y - hy) <= HANDLE:
                    self.drag = ("resize", e.x, e.y, list(self.boxes[self.sel]))
                    return
        # 命中已有框 → 选中并移动
        for k, (cx, cy, w, h) in enumerate(self.boxes):
            x0, y0 = self.to_canvas(cx - w / 2, cy - h / 2)
            x1, y1 = self.to_canvas(cx + w / 2, cy + h / 2)
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                self.sel = k
                self.redraw()
                self.drag = ("move", e.x, e.y, list(self.boxes[k]))
                return
        # 空白 → 新框
        self.sel = -1
        self.drag = ("new", e.x, e.y, None)

    def on_motion(self, e):
        if not self.drag:
            return
        mode, sx, sy, orig = self.drag
        if mode == "new":
            self.redraw()
            self.canvas.create_rectangle(sx, sy, e.x, e.y, outline="#00e5ff",
                                         width=2, tags="box")
            return
        if mode == "move":
            dnx, dny = (e.x - sx) / (self.W * self.scale), (e.y - sy) / (self.H * self.scale)
            cx, cy, w, h = orig
            self.boxes[self.sel] = [cx + dnx, cy + dny, w, h]
        elif mode == "resize":
            ox0, oy0 = self.to_canvas(orig[0] - orig[2] / 2, orig[1] - orig[3] / 2)
            ox1, oy1 = self.to_canvas(orig[0] + orig[2] / 2, orig[1] + orig[3] / 2)
            nx0, ny0 = self.to_norm(min(ox0, e.x), min(oy0, e.y))
            nx1, ny1 = self.to_norm(max(ox1, e.x), max(oy1, e.y))
            self.boxes[self.sel] = [(nx0 + nx1) / 2, (ny0 + ny1) / 2,
                                    abs(nx1 - nx0), abs(ny1 - ny0)]
        self.redraw()

    def on_release(self, e):
        if self.drag and self.drag[0] == "new":
            x0, x1 = sorted((self.drag[1], e.x))
            y0, y1 = sorted((self.drag[2], e.y))
            if x1 - x0 > 4 and y1 - y0 > 4:
                nx0, ny0 = self.to_norm(x0, y0)
                nx1, ny1 = self.to_norm(x1, y1)
                self.boxes.append([(nx0 + nx1) / 2, (ny0 + ny1) / 2,
                                   abs(nx1 - nx0), abs(ny1 - ny0)])
                self.sel = len(self.boxes) - 1
                self.save(silent=True)
            self.redraw()
        elif self.drag:
            self.save(silent=True)
            self.redraw()
        self.drag = None
        self.update_info()

    # ---------- 操作 ----------
    def delete_sel(self):
        if 0 <= self.sel < len(self.boxes):
            self.boxes.pop(self.sel)
            self.sel = -1
            self.redraw(); self.save(silent=True); self.update_info()

    def update_info(self):
        p = self.images[self.i]
        self.root.title(f"口腔病灶标注工具 — 第 {self.i+1}/{len(self.images)} 张 — {p.name}")
        self.info.config(text=(f"第 {self.i+1} / {len(self.images)} 张\n\n"
                               f"{p.name}\n尺寸 {self.W} x {self.H}\n\n"
                               f"当前框数：{len(self.boxes)}\n"
                               f"{'（空白图）' if not self.boxes else ''}"))

    def save(self, silent=False):
        p = self.images[self.i]
        lines = [f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}"
                 for cx, cy, w, h in self.boxes if w > 0 and h > 0]
        (self.label_dir / (p.stem + ".txt")).write_text("\n".join(lines), encoding="utf-8")
        if not silent:
            self.update_info()
            self.root.title(f"已保存 {p.stem}.txt")

    def nav(self, step: int):
        self.save(silent=True)
        self.load(self.i + step)

    def quit(self):
        self.save(silent=True)
        self.root.destroy()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default="datasets/pilot100/images")
    ap.add_argument("--labels", default="datasets/pilot100/final_labels")
    args = ap.parse_args()

    img_dir = Path(args.images)
    exts = {".jpg", ".jpeg", ".png", ".bmp"}
    images = sorted([p for p in img_dir.iterdir() if p.suffix.lower() in exts])
    if not images:
        print(f"没找到图片：{img_dir}")
        return 1
    print(f"共 {len(images)} 张")
    root = tk.Tk()
    App(root, images, Path(args.labels))
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
