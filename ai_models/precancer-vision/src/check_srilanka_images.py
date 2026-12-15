"""体检：检查 3,000 张图片是否有截断/损坏。"""
import sys
from pathlib import Path

from PIL import Image, ImageFile

SRC = Path("datasets/srilanka/Images")

bad, ok = [], 0
for i, p in enumerate(sorted(SRC.glob("*.jpg")), 1):
    try:
        with Image.open(p) as im:
            im.load()          # 强制解码，截断会在这里报错
        ok += 1
    except Exception as e:
        bad.append((p.name, p.stat().st_size, str(e)[:60]))
    if i % 500 == 0:
        print(f"  已检查 {i}", flush=True)

print(f"\n正常: {ok}   损坏: {len(bad)}")
for n, s, e in bad[:20]:
    print(f"  {n}  {s} bytes  {e}")
if len(bad) > 20:
    print(f"  ... 共 {len(bad)} 个")

Path("results").mkdir(exist_ok=True)
Path("results/srilanka_bad_images.txt").write_text(
    "\n".join(f"{n}\t{s}\t{e}" for n, s, e in bad), encoding="utf-8")
print("\n已写入 results/srilanka_bad_images.txt")
